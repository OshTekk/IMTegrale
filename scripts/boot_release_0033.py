"""Supervise the offline 0033 release rehearsal and validate its serial proof."""

import argparse
import hashlib
import re
import shutil
import sys
from functools import partial
from pathlib import Path

from boot_qualification_offline import CLOCK, CLOUD_INIT, boot
from supervise_qualification import positive_timeout, supervise

LOSS_SCENARIOS = (b"worker-loss", b"postgres-loss")


def loss_steps(scenario):
    yield rb"LOSS_READY " + scenario + rb" ready=200 web_pid=(?P<web_pid>[1-9][0-9]{0,9})"
    if scenario == b"postgres-loss":
        yield (
            rb"POSTGRES_TARGET data=migrated/data socket=migrated/socket"
            rb" system_id=(?P<cluster_id>[1-9][0-9]{0,19}) witness_id=(?P<witness_id>[1-9][0-9]{0,19})"
        )
    yield rb"LOSS_INJECT " + scenario + rb" at_cs=(?P<injected>[0-9]{1,12})"
    if scenario == b"worker-loss":
        yield (
            rb"WORKER_STOP pid=(?P<worker_pid>[1-9][0-9]{0,9}) signal=SIGSTOP heartbeat=present"
            rb" wait_cs=(?P<heartbeat_wait>[0-9]{1,4})"
        )
        yield rb"WORKER_FROZEN pid=(?P<frozen_pid>[1-9][0-9]{0,9}) state=T at_cs=(?P<frozen>[0-9]{1,12})"
        yield rb"WORKER_HEARTBEAT at_cs=(?P<heartbeat>[0-9]{1,12}) sql=present"
        yield (
            rb"WORKER_OBSERVED pid=(?P<observed_pid>[1-9][0-9]{0,9}) state=T"
            rb" at_cs=(?P<observed>[0-9]{1,12}) sql=unchanged"
        )
        yield rb"WORKER_KILLED pid=(?P<killed_pid>[1-9][0-9]{0,9}) signal=SIGKILL gone=yes"
    else:
        yield rb"POSTGRES_STOPPED mode=fast postmaster_pid=absent"
        yield rb"POSTGRES_READY ready=503 web_pid=(?P<surviving_pid>[1-9][0-9]{0,9}) witness=0029"
    yield rb"LOSS_QUIESCED " + scenario + rb" writers=stopped"


def recovery_step(scenario):
    return (
        rb"LOSS_RECOVERY " + scenario + rb" end_cs=(?P<ended>[0-9]{1,12})"
        rb" queues_start_cs=(?P<queues_start>[0-9]{1,12}) queues_end_cs=(?P<queues_end>[0-9]{1,12})"
    )


def rollback_step(scenario):
    return (
        rb"ROLLBACK " + scenario + rb" restore=(?P<restore_seconds>[0-9]|[1-9][0-9]|[12][0-9]{2}|300)"
        rb" queues=(?P<queues_seconds>[0-9]|[1-9][0-9]|1[01][0-9])"
    )


def proof_steps(*, exact_runtime=False):
    yield rb"ISOLATED"
    yield rb"RUNTIMES 0029 0033"
    if exact_runtime:
        yield rb"EXACT_RUNTIME mako=1\.4\.2 soupsieve=4\.0"
    yield rb"WITNESS 0029"
    for scenario in (b"nominal", b"after-migration", b"after-switch", b"worker-loss", b"postgres-loss"):
        yield rb"MIGRATED " + scenario + rb" 0029,0030,0031,0032,0033"
        if scenario == b"nominal":
            yield (
                rb"BUSINESS pass=11\.68 truncated=preserved competences=partial"
                rb" rankings=gpa,average results=isolated"
            )
        if scenario != b"after-migration":
            yield rb"ACTIVE " + scenario
        loss = scenario in LOSS_SCENARIOS
        if scenario == b"nominal":
            yield rb"STABLE seconds=(?:[6-9][0-9]|[1-9][0-9]{2,})"
        else:
            if loss:
                yield from loss_steps(scenario)
            yield rb"INTERRUPTED " + scenario
        if loss:
            yield recovery_step(scenario)
        yield rollback_step(scenario)
    yield rb"CLEANUP"


PREFIX = b"BOTNOTE_0033_"
SEQUENCE = tuple(re.compile(PREFIX + step) for step in proof_steps())
EXACT_SEQUENCE = tuple(re.compile(PREFIX + step) for step in proof_steps(exact_runtime=True))
LOSS_RECORDS = tuple(
    re.compile(PREFIX + step)
    for scenario in LOSS_SCENARIOS
    for step in (
        *loss_steps(scenario),
        rb"INTERRUPTED " + scenario,
        recovery_step(scenario),
        rollback_step(scenario),
    )
)
COMMON_FAILURE = (
    rb"prepare|activate|clock|web_pid|ready_before_(?:transport|http)|writers_not_(?:stopped|quiet)"
    rb"|rollback_(?:stop|restore|select|business|queues|witness|quiescence|budget)"
)
LOSS_FAILURE = re.compile(
    rb"BOTNOTE_ASSERT_FAIL id=(?:"
    rb"(?:worker_loss|postgres_loss)\.(?:" + COMMON_FAILURE + rb")"
    rb"|worker_loss\.(?:heartbeat_(?:before_stop|after_stop|after_observation)_(?:read|missing)"
    rb"|main_pid(?:_changed)?|signal_(?:stop|kill)|process_(?:state_read|not_stopped|survived_kill)"
    rb"|observation_window|heartbeat_advanced)"
    rb"|postgres_loss\.(?:cluster_id|(?:data|socket)_directory|postmaster_pid_(?:before|after)"
    rb"|stop|web_pid_changed|ready_after_(?:transport|http)|witness_unavailable)"
    rb") line=[1-9][0-9]{0,5}"
)
POWEROFF = re.compile(CLOCK + rb"reboot: Power down")
BASE_SHA256 = "97a181ea6e74f7621cea6fa8db4fc5062e21ae4ea163e3ca978f3ea378a3cc0d"
MIN_FREE_BYTES = 2 << 30
PHASE3_RECORDS = (
    b"BOTNOTE_PHASE3_APT dry_run=yes packages=unchanged",
    b"BOTNOTE_PHASE3_TIMER trigger=elapsed golden=pass soupsieve=4.0,4.1.3",
    b"BOTNOTE_PHASE3_MANUAL golden=pass",
    b"BOTNOTE_PHASE3_TIMER_CLEANUP disabled=yes inactive=yes",
    b"BOTNOTE_PHASE3_ATOMIC revision=0029",
    b"BOTNOTE_PHASE3_SEAL tampered=rejected quiescent=yes",
    b"BOTNOTE_PHASE3_DUMP restored=0029 witness_data=equal",
    *(
        b"BOTNOTE_PHASE3_ATOMIC revision=" + revision
        for revision in b"0033 0029 0029 0033 0029 0033 0029 0033 0029".split()
    ),
)


def phase3_records_complete(path):
    observed = []
    origins = set()
    with path.open("rb") as output:
        for raw in output:
            line = CLOUD_INIT.sub(b"", raw.rstrip(b"\r\n"), count=1)
            if POWEROFF.fullmatch(line):
                break
            if not line.startswith(b"BOTNOTE_PHASE3_"):
                continue
            if not raw.endswith(b"\n"):
                return False
            origin = CLOUD_INIT.match(raw) is not None
            if observed and line == observed[-1] and origin not in origins:
                origins.add(origin)
                continue
            observed.append(line)
            origins = {origin}
    return tuple(observed) == PHASE3_RECORDS


def phase3_guest_completed(path, *, exact_runtime=False):
    return guest_completed(path, exact_runtime=exact_runtime) and phase3_records_complete(path)


def loss_evidence_valid(fields):
    injected = fields["injected"]
    queues_start = fields["queues_start"]
    queues_end = fields["queues_end"]
    ended = fields["ended"]
    restore_duration = ended - injected
    queue_duration = queues_end - queues_start
    if not (
        injected <= queues_start <= queues_end <= ended
        and restore_duration <= 30000
        and queue_duration < 12000
        and fields["restore_seconds"] == restore_duration // 100
        and fields["queues_seconds"] == queue_duration // 100
    ):
        return False
    if "worker_pid" in fields:
        frozen = fields["frozen"]
        heartbeat = fields["heartbeat"]
        observed = fields["observed"]
        return (
            fields["worker_pid"] == fields["frozen_pid"] == fields["observed_pid"] == fields["killed_pid"]
            and fields["heartbeat_wait"] <= 1500
            and 0 <= frozen - injected <= 500
            and frozen <= heartbeat
            and observed - heartbeat >= 3500
            and observed <= queues_start
        )
    return fields["cluster_id"] != fields["witness_id"] and fields["web_pid"] == fields["surviving_pid"]


def guest_completed(path, *, exact_runtime=False):
    sequence = EXACT_SEQUENCE if exact_runtime else SEQUENCE
    completed = 0
    powered_off = False
    previous = None
    sources = set()
    fields = {}
    with path.open("rb") as output:
        for raw in output:
            line = CLOUD_INIT.sub(b"", raw.rstrip(b"\r\n"), count=1)
            if line.startswith((b"BOTNOTE_ASSERT_FAIL", b"BOTNOTE_PREPARATION_FAILED")):
                return False
            if line.startswith(b"qemu-system-aarch64:") and b"No space left on device" in line:
                return False
            if line.startswith(PREFIX):
                if not raw.endswith(b"\n") or powered_off:
                    return False
                origin = CLOUD_INIT.match(raw) is not None
                if line == previous and origin not in sources:
                    sources.add(origin)
                    continue
                if completed == len(sequence):
                    return False
                match = sequence[completed].fullmatch(line)
                if match is None:
                    return False
                fields.update((key, int(value)) for key, value in match.groupdict().items())
                if line.startswith(PREFIX + b"ROLLBACK "):
                    if "injected" in fields and not loss_evidence_valid(fields):
                        return False
                    fields.clear()
                completed += 1
                previous = line
                sources = {origin}
            elif POWEROFF.fullmatch(line):
                if not raw.endswith(b"\n") or completed != len(sequence) or powered_off:
                    return False
                powered_off = True
    return powered_off


def sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def seal_evidence(evidence):
    with (evidence / "output.log").open("rb") as serial, (evidence / "loss-evidence.log").open("xb") as loss:
        for raw in serial:
            if not raw.endswith(b"\n"):
                continue
            line = CLOUD_INIT.sub(b"", raw.rstrip(b"\r\n"), count=1)
            if LOSS_FAILURE.fullmatch(line):
                loss.write(line + b"\n")
                break
            if any(record.fullmatch(line) for record in LOSS_RECORDS):
                loss.write(line + b"\n")
    with (evidence / "serial.sha256").open("x", encoding="ascii") as manifest:
        for name in ("output.log", "supervisor.jsonl", "loss-evidence.log"):
            manifest.write(f"{sha256(evidence / name)}  {name}\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    for option in ("base", "seed", "bios"):
        parser.add_argument(f"--{option}", required=True, type=Path)
    parser.add_argument("--timeout", required=True, type=positive_timeout)
    parser.add_argument("--phase3", action="store_true", help="require the additional Phase 3 guest proof")
    parser.add_argument("--exact-runtime", action="store_true", help="require the sealed 6d77a27 runtime marker")
    options = parser.parse_args()
    if options.exact_runtime and not options.phase3:
        parser.error("--exact-runtime requires --phase3")
    base, seed, bios = (path.resolve(strict=True) for path in (options.base, options.seed, options.bios))
    inputs = [str(path) for path in (base, seed, bios)]
    if any("," in path for path in (*inputs, str(options.evidence.resolve()))):
        parser.error("QEMU paths must be free of commas")
    if sha256(base) != BASE_SHA256:
        parser.error("unexpected Debian reference image digest")
    seed_manifest = seed.with_name("image.sha256")
    if seed_manifest.read_text(encoding="ascii") != f"{sha256(seed)}  {seed.name}\n":
        parser.error("unexpected qualification ISO digest")
    evidence = options.evidence.resolve()
    volume_path = next(path for path in (evidence, *evidence.parents) if path.is_dir())
    available = shutil.disk_usage(volume_path).free
    if available < MIN_FREE_BYTES:
        parser.error(
            f"insufficient host storage for QEMU overlay: {available} bytes free, need {MIN_FREE_BYTES}"
        )
    command = [sys.executable, "-B", str(Path(__file__).resolve()), "--boot", *inputs]
    verifier = phase3_guest_completed if options.phase3 else guest_completed
    if options.exact_runtime:
        verifier = partial(verifier, exact_runtime=True)
    status = supervise(options.evidence, command, options.timeout, verifier)
    seal_evidence(options.evidence)
    return status


if __name__ == "__main__":
    if sys.argv[1:2] == ["--boot"]:
        boot(*sys.argv[2:], memory_mib="2560", disk_write_error="report")
    else:
        raise SystemExit(main())
