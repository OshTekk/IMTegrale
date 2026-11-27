import hashlib
import io
import subprocess
import tempfile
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

    def completed(self, proof):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "serial.log"
            log.write_bytes(proof)
            return guest_completed(log)

    def test_complete(self):
        self.assertTrue(self.completed(PROOF))
        self.assertTrue(self.completed(PROOF.replace(b"BOTNOTE_", b"[  18.1] cloud-init[1]: BOTNOTE_")))
        mirrored = b"".join(
            line + (b"[  18.1] cloud-init[1]: " + line if line.startswith(b"BOTNOTE_") else b"")
            for line in PROOF.splitlines(keepends=True)
        )
        self.assertTrue(self.completed(mirrored))

    def test_seals_serial_and_supervisor_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            evidence = Path(directory)
            messages = {"output.log": PROOF, "supervisor.jsonl": b'{"verdict":"pass"}\n'}
            for name, data in messages.items():
                (evidence / name).write_bytes(data)
            seal_evidence(evidence)
            expected = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n" for name, data in messages.items())
            self.assertEqual((evidence / "serial.sha256").read_text(), expected)

    def test_missing_out_of_order_and_failed_proofs(self):
        for proof in (
            PROOF.replace(b"BOTNOTE_0033_ACTIVE after-switch\n", b""),
            PROOF.replace(b"ACTIVE after-switch", b"ACTIVE after-migration"),
            PROOF.replace(b"restore=10 queues=8", b"restore=301 queues=8", 1),
            PROOF.replace(b"restore=10 queues=8", b"restore=10 queues=120", 1),
            PROOF.replace(b"seconds=60", b"seconds=59"),
            b"".join(line for line in PROOF.splitlines(keepends=True) if b"_BUSINESS " not in line),
            PROOF + b"[  100.0] cloud-init[8]: BOTNOTE_0033_FAILED line=12\n",
            PROOF + b"BOTNOTE_ASSERT_FAIL id=restored.calendar\n",
            PROOF + b"qemu-system-aarch64: Failed flush: No space left on device\n",
            PROOF.replace(b"BOTNOTE_0033_ISOLATED\n", b"BOTNOTE_0033_ISOLATED\n" * 2),
            PROOF[:-1],
        ):
            with self.subTest(proof=proof):
                self.assertFalse(self.completed(proof))

    def test_rollback_rechecks_quiescence_after_resuming_legacy_writers(self):
        script = Path(__file__).with_name("release_0033_guest.sh").read_text()
        rollback = script.split("\nrollback() {\n", 1)[1].split("\n}\n", 1)[0]
        after_resume = rollback.split("\n    queue_restored_check\n", 1)[1]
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
