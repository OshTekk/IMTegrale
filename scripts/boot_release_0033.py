"""Supervise the offline 0033 release rehearsal and validate its serial proof."""

import argparse
import hashlib
import re
import shutil
import sys
from pathlib import Path

from boot_qualification_offline import CLOCK, CLOUD_INIT, boot
from supervise_qualification import positive_timeout, supervise


def proof_steps():
    yield rb"ISOLATED"
    yield rb"RUNTIMES 0029 0033"
    yield rb"WITNESS 0029"
    for scenario in (b"nominal", b"after-migration", b"after-switch", b"worker-loss", b"postgres-loss"):
        yield rb"MIGRATED " + scenario + rb" 0029,0030,0031,0032,0033"
        if scenario == b"nominal":
            yield rb"BUSINESS pass=11\.68 truncated=preserved competences=partial rankings=gpa,average results=isolated"
        if scenario != b"after-migration":
            yield rb"ACTIVE " + scenario
        if scenario == b"nominal":
            yield rb"STABLE seconds=(?:[6-9][0-9]|[1-9][0-9]{2,})"
        else:
            yield rb"INTERRUPTED " + scenario
        yield rb"ROLLBACK " + scenario + rb" restore=(?:[0-9]|[1-9][0-9]|[12][0-9]{2}|300) queues=(?:[0-9]|[1-9][0-9]|1[01][0-9])"
    yield rb"CLEANUP"


PREFIX = b"BOTNOTE_0033_"
SEQUENCE = tuple(re.compile(PREFIX + step) for step in proof_steps())
POWEROFF = re.compile(CLOCK + rb"reboot: Power down")
BASE_SHA256 = "97a181ea6e74f7621cea6fa8db4fc5062e21ae4ea163e3ca978f3ea378a3cc0d"
MIN_FREE_BYTES = 2 << 30


def guest_completed(path):
    completed = 0
    powered_off = False
    previous = None
    sources = set()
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
                if completed == len(SEQUENCE) or not SEQUENCE[completed].fullmatch(line):
                    return False
                completed += 1
                previous = line
                sources = {origin}
            elif POWEROFF.fullmatch(line):
                if not raw.endswith(b"\n") or completed != len(SEQUENCE) or powered_off:
                    return False
                powered_off = True
    return powered_off


def sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def seal_evidence(evidence):
    with (evidence / "serial.sha256").open("x", encoding="ascii") as manifest:
        for name in ("output.log", "supervisor.jsonl"):
            manifest.write(f"{sha256(evidence / name)}  {name}\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    for option in ("base", "seed", "bios"):
        parser.add_argument(f"--{option}", required=True, type=Path)
    parser.add_argument("--timeout", required=True, type=positive_timeout)
    options = parser.parse_args()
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
        parser.error(f"insufficient host storage for QEMU overlay: {available} bytes free, need {MIN_FREE_BYTES}")
    command = [sys.executable, "-B", str(Path(__file__).resolve()), "--boot", *inputs]
    status = supervise(options.evidence, command, options.timeout, guest_completed)
    seal_evidence(options.evidence)
    return status


if __name__ == "__main__":
    if sys.argv[1:2] == ["--boot"]:
        boot(*sys.argv[2:], memory_mib="2560", disk_write_error="report")
    else:
        raise SystemExit(main())
