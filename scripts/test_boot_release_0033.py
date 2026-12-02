import hashlib
import io
import subprocess
import tempfile
import threading
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import boot_release_0033 as release
from boot_release_0033 import guest_completed, seal_evidence


PROOF = b"""BOTNOTE_0033_ISOLATED
BOTNOTE_0033_RUNTIMES 0029 0033
BOTNOTE_0033_WITNESS 0029
BOTNOTE_0033_MIGRATED nominal 0029,0030,0031,0032,0033
BOTNOTE_0033_BUSINESS pass=11.68 truncated=preserved competences=partial rankings=gpa,average results=isolated
BOTNOTE_0033_ACTIVE nominal
BOTNOTE_0033_STABLE seconds=60
BOTNOTE_0033_ROLLBACK nominal restore=10 queues=8
BOTNOTE_0033_MIGRATED after-migration 0029,0030,0031,0032,0033
BOTNOTE_0033_INTERRUPTED after-migration
BOTNOTE_0033_ROLLBACK after-migration restore=10 queues=8
BOTNOTE_0033_MIGRATED after-switch 0029,0030,0031,0032,0033
BOTNOTE_0033_ACTIVE after-switch
BOTNOTE_0033_INTERRUPTED after-switch
BOTNOTE_0033_ROLLBACK after-switch restore=10 queues=8
BOTNOTE_0033_MIGRATED worker-loss 0029,0030,0031,0032,0033
BOTNOTE_0033_ACTIVE worker-loss
BOTNOTE_0033_INTERRUPTED worker-loss
BOTNOTE_0033_ROLLBACK worker-loss restore=10 queues=8
BOTNOTE_0033_MIGRATED postgres-loss 0029,0030,0031,0032,0033
BOTNOTE_0033_ACTIVE postgres-loss
BOTNOTE_0033_INTERRUPTED postgres-loss
BOTNOTE_0033_ROLLBACK postgres-loss restore=10 queues=8
BOTNOTE_0033_CLEANUP
[   99.000] reboot: Power down
"""

DETAILED_PROOF = PROOF.replace(
    b"BOTNOTE_0033_INTERRUPTED worker-loss",
    b"""BOTNOTE_0033_LOSS_READY worker-loss ready=200 web_pid=40
BOTNOTE_0033_LOSS_INJECT worker-loss at_cs=1100
BOTNOTE_0033_WORKER_STOP pid=42 signal=SIGSTOP heartbeat=present wait_cs=100
BOTNOTE_0033_WORKER_FROZEN pid=42 state=T at_cs=1200
BOTNOTE_0033_WORKER_HEARTBEAT at_cs=1200 sql=present
BOTNOTE_0033_WORKER_OBSERVED pid=42 state=T at_cs=4700 sql=unchanged
BOTNOTE_0033_WORKER_KILLED pid=42 signal=SIGKILL gone=yes
BOTNOTE_0033_LOSS_QUIESCED worker-loss writers=stopped
BOTNOTE_0033_INTERRUPTED worker-loss""",
).replace(
    b"BOTNOTE_0033_INTERRUPTED postgres-loss",
    b"""BOTNOTE_0033_LOSS_READY postgres-loss ready=200 web_pid=40
BOTNOTE_0033_POSTGRES_TARGET data=migrated/data socket=migrated/socket system_id=12345 witness_id=67890
BOTNOTE_0033_LOSS_INJECT postgres-loss at_cs=7000
BOTNOTE_0033_POSTGRES_STOPPED mode=fast postmaster_pid=absent
BOTNOTE_0033_POSTGRES_READY ready=503 web_pid=40 witness=0029
BOTNOTE_0033_LOSS_QUIESCED postgres-loss writers=stopped
BOTNOTE_0033_INTERRUPTED postgres-loss""",
).replace(
    b"BOTNOTE_0033_ROLLBACK worker-loss restore=10 queues=8",
    b"""BOTNOTE_0033_LOSS_RECOVERY worker-loss end_cs=6000 queues_start_cs=5000 queues_end_cs=5900
BOTNOTE_0033_ROLLBACK worker-loss restore=49 queues=9""",
).replace(
    b"BOTNOTE_0033_ROLLBACK postgres-loss restore=10 queues=8",
    b"""BOTNOTE_0033_LOSS_RECOVERY postgres-loss end_cs=9000 queues_start_cs=8000 queues_end_cs=8900
BOTNOTE_0033_ROLLBACK postgres-loss restore=20 queues=9""",
)


class ReleaseProofTest(unittest.TestCase):
    def test_low_host_space_rejects_before_launching_qemu(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base, seed, bios = (root / name for name in ("base", "seed", "bios"))
            for path in (base, seed, bios):
                path.touch()
            digest = release.sha256(base)
            (root / "image.sha256").write_text(f"{digest}  {seed.name}\n")
            argv = [
                "boot", str(root / "new" / "vm"), "--base", str(base),
                "--seed", str(seed), "--bios", str(bios), "--timeout", "900",
            ]
            stderr = io.StringIO()
            with (
                patch("sys.argv", argv),
                patch.object(release, "BASE_SHA256", digest),
                patch("shutil.disk_usage", return_value=SimpleNamespace(free=1 << 30)) as disk_usage,
                patch.object(release, "supervise") as supervise,
                redirect_stderr(stderr),
                self.assertRaises(SystemExit) as rejected,
            ):
                release.main()
            disk_usage.assert_called_once_with(root.resolve())
            supervise.assert_not_called()
            self.assertEqual(rejected.exception.code, 2)
            self.assertIn("insufficient host storage for QEMU overlay", stderr.getvalue())
            self.assertFalse((root / "new").exists())

    def completed(self, proof, verifier=guest_completed, **options):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "serial.log"
            log.write_bytes(proof)
            return verifier(log, **options)

    def test_exact_runtime_requires_the_expected_marker_before_witness(self):
        witness = b"BOTNOTE_0033_WITNESS 0029\n"
        marker = b"BOTNOTE_0033_EXACT_RUNTIME mako=1.4.2 soupsieve=4.0\n"
        phase3 = DETAILED_PROOF.replace(
            b"[   99.000] reboot: Power down",
            b"\n".join(release.PHASE3_RECORDS) + b"\n[   99.000] reboot: Power down",
        )
        exact = phase3.replace(witness, marker + witness)
        verifier = release.phase3_guest_completed
        self.assertTrue(self.completed(phase3, verifier))
        self.assertFalse(self.completed(exact, verifier))
        self.assertTrue(self.completed(exact, verifier, exact_runtime=True))
        for invalid in (
            phase3,
            exact.replace(marker, marker * 2),
            exact.replace(b"mako=1.4.2", b"mako=1.3.12"),
            exact.replace(b"soupsieve=4.0\n", b"soupsieve=4.1.3\n"),
            phase3.replace(witness, witness + marker),
            exact.replace(release.PHASE3_RECORDS[0] + b"\n", b""),
        ):
            with self.subTest(invalid=invalid):
                self.assertFalse(self.completed(invalid, verifier, exact_runtime=True))

    def test_complete(self):
        self.assertTrue(self.completed(DETAILED_PROOF))
        self.assertTrue(self.completed(DETAILED_PROOF.replace(b"BOTNOTE_", b"[  18.1] cloud-init[1]: BOTNOTE_")))
        mirrored = b"".join(
            line + (b"[  18.1] cloud-init[1]: " + line if line.startswith(b"BOTNOTE_") else b"")
            for line in DETAILED_PROOF.splitlines(keepends=True)
        )
        self.assertTrue(self.completed(mirrored))
        boundary = DETAILED_PROOF.replace(
            b"end_cs=6000 queues_start_cs=5000 queues_end_cs=5900",
            b"end_cs=31100 queues_start_cs=5000 queues_end_cs=16999",
        ).replace(b"restore=49 queues=9", b"restore=300 queues=119")
        self.assertTrue(self.completed(boundary))
        self.assertFalse(self.completed(boundary.replace(b"queues_end_cs=16999", b"queues_end_cs=17000")))
        self.assertFalse(self.completed(boundary.replace(b"end_cs=31100", b"end_cs=31101")))

    def test_seals_serial_and_supervisor_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            failed = b"BOTNOTE_ASSERT_FAIL id=postgres_loss.ready_after_transport line=42\n"
            messages = {
                "output.log": DETAILED_PROOF + b"fixture-secret\n" + failed
                + b"BOTNOTE_ASSERT_FAIL id=worker_loss.fixture_secret line=43\n",
                "supervisor.jsonl": b'{"verdict":"fail"}\n',
            }
            for name, data in messages.items():
                (evidence / name).write_bytes(data)
            seal_evidence(evidence)
            expurgated = (evidence / "loss-evidence.log").read_bytes()
            self.assertIn(b"BOTNOTE_0033_POSTGRES_READY ready=503", expurgated)
            self.assertIn(failed, expurgated)
            self.assertNotIn(b"fixture", expurgated)
            self.assertNotIn(b"BUSINESS", expurgated)
            messages["loss-evidence.log"] = expurgated
            expected = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in messages.items())
            self.assertEqual((evidence / "serial.sha256").read_text(), expected)

    def test_missing_out_of_order_and_failed_proofs(self):
        for proof in (
            PROOF,
            DETAILED_PROOF.replace(b"wait_cs=100", b"wait_cs=1501"),
            DETAILED_PROOF.replace(b"at_cs=4700 sql=unchanged", b"at_cs=4699 sql=unchanged"),
            DETAILED_PROOF.replace(b"WORKER_KILLED pid=42", b"WORKER_KILLED pid=43"),
            DETAILED_PROOF.replace(b"witness_id=67890", b"witness_id=12345"),
            DETAILED_PROOF.replace(b"web_pid=40 witness=0029", b"web_pid=41 witness=0029"),
            DETAILED_PROOF.replace(b"ready=503", b"ready=timeout"),
            DETAILED_PROOF.replace(b"queues_end_cs=5900", b"queues_end_cs=4999"),
            DETAILED_PROOF.replace(b"sql=unchanged", b"sql=unchanged details=fixture-secret"),
            DETAILED_PROOF.replace(b"BOTNOTE_0033_ACTIVE after-switch\n", b""),
            DETAILED_PROOF.replace(b"ACTIVE after-switch", b"ACTIVE after-migration"),
            DETAILED_PROOF.replace(b"restore=10 queues=8", b"restore=301 queues=8", 1),
            DETAILED_PROOF.replace(b"restore=10 queues=8", b"restore=10 queues=120", 1),
            DETAILED_PROOF.replace(b"seconds=60", b"seconds=59"),
            b"".join(line for line in DETAILED_PROOF.splitlines(keepends=True) if b"_BUSINESS " not in line),
            DETAILED_PROOF + b"[  100.0] cloud-init[8]: BOTNOTE_0033_FAILED line=12\n",
            DETAILED_PROOF + b"BOTNOTE_ASSERT_FAIL id=restored.calendar\n",
            DETAILED_PROOF + b"BOTNOTE_ASSERT_FAIL id=worker_loss.heartbeat_after_stop_missing\n",
            DETAILED_PROOF + b"qemu-system-aarch64: Failed flush: No space left on device\n",
            DETAILED_PROOF.replace(b"BOTNOTE_0033_ISOLATED\n", b"BOTNOTE_0033_ISOLATED\n" * 2),
            DETAILED_PROOF[:-1],
        ):
            with self.subTest(proof=proof):
                self.assertFalse(self.completed(proof))

    def test_rollback_rechecks_quiescence_after_resuming_legacy_writers(self):
        script = Path(__file__).with_name("release_0033_guest.sh").read_text()
        rollback = script.split("\nrollback() {\n", 1)[1].split("\n}\n", 1)[0]
        after_resume = rollback.rsplit("\n        queue_restored_check\n", 1)[1]
        before_stop = after_resume.split("\n    stop_cluster restored\n", 1)[0]
        self.assertIn("\n    stop_writers\n    assert_quiet restored\n", "\n" + before_stop + "\n")

    def test_guest_calls_peer_tools_from_public_lab_directory(self):
        script = Path(__file__).with_name("release_0033_guest.sh").read_text()
        self.assertIn("\nmedia=$PWD\ncd /opt/botnote-lab\n", script)
        self.assertIn('as_migrator "$old" witness python - < "$media/seed-queues.py"', script)

    def test_legacy_queue_budget_helper_is_strict(self):
        script = Path(__file__).with_name("release_0033_guest.sh").read_text()
        helper = "within_restore_budget() {" + script.split("\nwithin_restore_budget() {", 1)[1].split("\n}", 1)[0] + "\n}"
        subprocess.run(["bash", "-ec", f"{helper}\nSECONDS=119; within_restore_budget 0; ! within_restore_budget -1"], check=True)

    def run_worker_loss(self, scenario):
        script = Path(__file__).with_name("release_0033_guest.sh").read_text()
        helpers = script.split("\nloss_clock() {", 1)[1].split("\nrollback() {", 1)[0]
        branch = script.split("\n        worker-loss)\n", 1)[1].split("\n            ;;", 1)[0]
        sandbox = r'''
set -Eeuo pipefail
scenario=$1
child=$2
signal_sent=no
retried=no
window_elapsed=no
ready_status() { printf '200\n'; }
loss_clock() { printf '%s\n' "$((SECONDS * 100))"; }
systemctl() {
    case "$1:$2" in
        show:botnote-sync-worker.service)
            if [[ $scenario == replaced && $window_elapsed == yes ]]; then
                printf '%s\n' "$((child + 1))"
            else
                printf '%s\n' "$child"
            fi
            ;;
        show:botnote-web.service) printf '123\n' ;;
        kill:--kill-who=main)
            shift 2
            printf 'signal=%s\n' "$2"
            if [[ $scenario == never-stops ]]; then return 0; fi
            kill -s "${2#SIG}" "$child"
            if [[ $2 == SIGSTOP ]]; then
                signal_sent=yes
                local deadline=$((SECONDS + 2))
                until [[ $(command ps -o state= -p "$child") =~ ^[[:space:]]*T ]]; do
                    if (( SECONDS >= deadline )); then return 2; fi
                    command sleep 0.01
                done
            fi
            ;;
        *) return 2 ;;
    esac
}
ps() {
    local state
    state=$(command ps "$@") || return
    if [[ $scenario == delayed-stop && $retried == no ]]; then
        printf ' S\n'
    elif [[ $scenario == delayed-stop ]]; then
        printf '  %s\n' "$state"
    else
        read -r state <<< "$state"
        printf '%s\n' "$state"
    fi
}
sleep() {
    if [[ $1 == 35 ]]; then
        printf 'observation=35\n'
        window_elapsed=yes
        SECONDS=$((SECONDS + 35))
    else
        command sleep 0.01
        SECONDS=$((SECONDS + 1))
        retried=yes
    fi
}
sql() {
    case $scenario in
        missing-before-stop) return 0 ;;
        missing-after-stop) if [[ $signal_sent == yes ]]; then return 0; fi ;;
        read-error) if [[ $signal_sent == yes ]]; then return 2; fi ;;
        missing-after-observation) if [[ $window_elapsed == yes ]]; then return 0; fi ;;
        advanced) if [[ $window_elapsed == yes ]]; then printf 'new-heartbeat\n'; return 0; fi ;;
    esac
    printf 'fixture-secret-heartbeat\n'
}
'''
        with subprocess.Popen(["sleep", "60"]) as worker:
            reaper = threading.Thread(target=worker.wait)
            reaper.start()
            try:
                result = subprocess.run(
                    ["bash", "-c", f"loss_clock() {{{helpers}\n{sandbox}\n{branch}",
                     "fixture", scenario, str(worker.pid)],
                    capture_output=True, text=True, timeout=15,
                )
                result.worker_pid = worker.pid
                return result
            finally:
                worker.kill()
                reaper.join()

    def test_worker_loss_waits_for_delayed_and_padded_stopped_state(self):
        result = self.run_worker_loss("delayed-stop")
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        self.assertIn(f"BOTNOTE_0033_WORKER_KILLED pid={result.worker_pid} signal=SIGKILL gone=yes", result.stdout)
        self.assertNotIn("fixture-secret-heartbeat", result.stdout + result.stderr)

    def test_worker_loss_reports_missing_heartbeat_after_confirming_stop(self):
        result = self.run_worker_loss("missing-after-stop")
        self.assertEqual(result.returncode, 1)
        self.assertEqual(self.fixture_events(result), ["signal=SIGSTOP"])
        self.assertIn("BOTNOTE_ASSERT_FAIL id=worker_loss.heartbeat_after_stop_missing", result.stderr)

    def test_worker_loss_rejects_unconfirmed_stop_and_invalid_heartbeats(self):
        for scenario, diagnostic, events in (
            ("never-stops", "process_not_stopped", ["signal=SIGSTOP"]),
            ("missing-before-stop", "heartbeat_before_stop_missing", []),
            ("read-error", "heartbeat_after_stop_read", ["signal=SIGSTOP"]),
            ("missing-after-observation", "heartbeat_after_observation_missing", ["signal=SIGSTOP", "observation=35"]),
            ("advanced", "heartbeat_advanced", ["signal=SIGSTOP", "observation=35"]),
            ("replaced", "main_pid_changed", ["signal=SIGSTOP", "observation=35"]),
        ):
            with self.subTest(scenario=scenario):
                result = self.run_worker_loss(scenario)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(self.fixture_events(result), events)
                self.assertIn(f"BOTNOTE_ASSERT_FAIL id=worker_loss.{diagnostic}", result.stderr)

    def fixture_events(self, result):
        return [line for line in result.stdout.splitlines() if not line.startswith("BOTNOTE_0033_")]

    def run_postgres_loss(self, fixture):
        script = Path(__file__).with_name("release_0033_guest.sh").read_text()
        helpers = script.split("\nloss_clock() {", 1)[1].split("\nrollback() {", 1)[0]
        sandbox = r'''
set -Eeuo pipefail
fixture=$1 root=$2 pg=/mock/tools witness_id=67890
data_file=$root/migrated/data/postmaster.pid
mkdir -p "$root/migrated/data"
touch "$data_file"
loss_clock() { printf '7000\n'; }
systemctl() {
    [[ $* == "show botnote-web.service -p MainPID --value" ]] || return 2
    if [[ $fixture == replaced && ! -f $data_file ]]; then
        printf '41\n'
    else
        printf '40\n'
    fi
}
ready_status() {
    if [[ -f $data_file || $fixture == wrong-http ]]; then
        printf '200\n'
    elif [[ $fixture == transport-error ]]; then
        printf 'fixture-secret URL\n' >&2
        return 28
    else
        printf '503\n'
    fi
}
identifier() {
    if [[ $1 == witness || $fixture == wrong-id ]]; then
        printf '67890\n'
    else
        printf '12345\n'
    fi
}
sql() {
    case "$1:$3" in
        "migrated:SHOW data_directory")
            printf '%s\n' "$root/migrated/data" ;;
        "migrated:SHOW unix_socket_directories")
            if [[ $fixture == wrong-socket ]]; then
                printf '/fixture-secret/socket\n'
            else
                printf '%s\n' "$root/migrated/socket"
            fi ;;
        "witness:SELECT version_num FROM alembic_version")
            printf '0029\n'
            if [[ $fixture == witness-lost ]]; then return 2; fi ;;
        *) return 2 ;;
    esac
}
pguser() {
    [[ $* == "$pg/pg_ctl -D $root/migrated/data -m fast -w -t 60 stop" ]] || return 2
    if [[ $fixture == stop-failed ]]; then return 2; fi
    if [[ $fixture == pid-remains ]]; then return 0; fi
    rm "$data_file"
}
postgres_loss
'''
        with tempfile.TemporaryDirectory() as root:
            return subprocess.run(
                ["bash", "-c", f"loss_clock() {{{helpers}\n{sandbox}", "fixture", fixture, root],
                capture_output=True, text=True, timeout=10,
            )

    def test_postgres_loss_collects_expurgated_guest_proof(self):
        result = self.run_postgres_loss("success")
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        self.assertEqual(result.stderr, "")
        start = DETAILED_PROOF.index(b"BOTNOTE_0033_LOSS_READY postgres-loss")
        end = DETAILED_PROOF.index(b"BOTNOTE_0033_LOSS_QUIESCED postgres-loss")
        self.assertEqual(result.stdout.encode(), DETAILED_PROOF[start:end])

    def test_postgres_loss_fails_closed_with_first_expurgated_assertion(self):
        for fixture, diagnostic in (
            ("wrong-id", "cluster_id"),
            ("wrong-socket", "socket_directory"),
            ("stop-failed", "stop"),
            ("pid-remains", "postmaster_pid_after"),
            ("replaced", "web_pid_changed"),
            ("wrong-http", "ready_after_http"),
            ("transport-error", "ready_after_transport"),
            ("witness-lost", "witness_unavailable"),
        ):
            with self.subTest(fixture=fixture):
                result = self.run_postgres_loss(fixture)
                self.assertEqual(result.returncode, 1)
                self.assertNotIn("BOTNOTE_0033_POSTGRES_READY", result.stdout)
                self.assertRegex(result.stderr, rf"\ABOTNOTE_ASSERT_FAIL id=postgres_loss\.{diagnostic} line=\d+\n\Z")
                self.assertNotIn("fixture-secret", result.stdout + result.stderr)
