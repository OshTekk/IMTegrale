import json
import subprocess
import sys
import tempfile
import unittest
from functools import partial
from pathlib import Path

from phase3_reboot_proof import reboot_completed
from supervise_qualification import supervise


TRANSACTION = b"a" * 64
FIRST = b"37a9efd5-96fa-4a36-beec-a7c990535523"
SECOND = b"729088c8-963a-44eb-8ef2-922d1e2cca3e"
RESTART = b"[  91.123] reboot: Restarting system\n"
POWEROFF = b"[  71.234] reboot: Power down\n"
CLEANUP = b"BOTNOTE_PHASE3_REBOOT_CLEANUP id=" + SECOND + b"\n"
SUCCESS = b"".join((
    b"BOTNOTE_PHASE3_REBOOT_BOOT id=" + FIRST + b"\n",
    b"BOTNOTE_PHASE3_REBOOT_REQUEST id=" + FIRST + b" transaction=" + TRANSACTION + b"\n",
    RESTART,
    b"BOTNOTE_PHASE3_REBOOT_RESUME id=" + SECOND + b" previous=" + FIRST
    + b" transaction=" + TRANSACTION + b"\n",
    CLEANUP,
    POWEROFF,
))


class RebootProofTest(unittest.TestCase):
    def test_distinct_boots_and_final_poweroff(self):
        with tempfile.TemporaryDirectory() as root:
            log = Path(root) / "serial.log"
            log.write_bytes(b"firmware banner\r\n" + SUCCESS.replace(b"\n", b"\r\n"))
            self.assertTrue(reboot_completed(log, TRANSACTION))

    def test_rejects_invalid_and_incomplete_chronologies(self):
        cases = {
            "first boot alone": SUCCESS.split(RESTART)[0] + RESTART,
            "poweroff instead of reboot": SUCCESS.replace(RESTART, POWEROFF),
            "no kernel reboot": SUCCESS.replace(RESTART, b""),
            "same boot": SUCCESS.replace(SECOND, FIRST),
            "zero boot id": SUCCESS.replace(SECOND, b"00000000-0000-0000-0000-000000000000"),
            "wrong transaction": SUCCESS.replace(TRANSACTION, b"b" * 64),
            "wrong previous boot": SUCCESS.replace(b"previous=" + FIRST, b"previous=" + SECOND),
            "second reboot": SUCCESS.replace(POWEROFF, RESTART + POWEROFF),
            "no cleanup": SUCCESS.replace(CLEANUP, b""),
            "wrong cleanup boot": SUCCESS.replace(CLEANUP, CLEANUP.replace(SECOND, FIRST)),
            "no final poweroff": SUCCESS.removesuffix(POWEROFF),
            "duplicate poweroff": SUCCESS + POWEROFF,
            "partial poweroff": SUCCESS.rstrip(b"\n"),
            "late boot evidence": SUCCESS + SUCCESS.splitlines(keepends=True)[0],
            "assertion failure": SUCCESS + b"BOTNOTE_ASSERT_FAIL id=reboot line=1\n",
            "cloud-init failure": SUCCESS + b"[  71.233] cloud-init[31]: BOTNOTE_PREPARATION_FAILED\n",
            "disk full": SUCCESS + b"qemu-system-aarch64: No space left on device\n",
        }
        with tempfile.TemporaryDirectory() as root:
            log = Path(root) / "serial.log"
            for case, serial in cases.items():
                with self.subTest(case=case):
                    log.write_bytes(serial)
                    self.assertFalse(reboot_completed(log, TRANSACTION))

    def test_offline_command_binds_proof_to_supplied_digest(self):
        with tempfile.TemporaryDirectory() as root:
            log = Path(root) / "serial.log"
            log.write_bytes(SUCCESS)
            verifier = Path(__file__).with_name("phase3_reboot_proof.py")
            command = [sys.executable, "-B", str(verifier), str(log)]
            for digest, expected in ((TRANSACTION, 0), (b"b" * 64, 1), (b"bad-digest", 1)):
                with self.subTest(digest=digest):
                    result = subprocess.run([*command, "--transaction-sha256", digest.decode()], check=False)
                    self.assertEqual(result.returncode, expected)

    def test_process_exit_and_workspace_cleanup_are_required(self):
        cases = ((SUCCESS, 0, 0), (SUCCESS, 4, 1), (SUCCESS.removesuffix(POWEROFF), 0, 1))
        with tempfile.TemporaryDirectory() as root:
            for index, (serial, exit_code, expected) in enumerate(cases):
                with self.subTest(index=index):
                    evidence = Path(root) / str(index)
                    child = (
                        "from pathlib import Path; import sys; "
                        "Path('overlay').touch(); "
                        f"sys.stdout.buffer.write({serial!r}); sys.exit({exit_code})"
                    )
                    status = supervise(
                        evidence, [sys.executable, "-B", "-c", child], 10,
                        partial(reboot_completed, transaction=TRANSACTION),
                    )
                    self.assertEqual(status, expected)
                    self.assertEqual((evidence / "output.log").read_bytes(), serial)
                    result = json.loads((evidence / "supervisor.jsonl").read_text().splitlines()[-1])
                    self.assertEqual(result["terminal_proof"], expected == 0)
                    self.assertTrue(result["cleanup_ok"])
                    self.assertFalse((evidence / "work").exists())
