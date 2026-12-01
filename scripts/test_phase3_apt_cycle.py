import hashlib
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from phase3_apt_cycle import rehearsal_clock, run_cycle


TX = b"a" * 64
DUMP = b"b" * 64
FIRST = b"a1b00000-0000-0000-0000-000000000001"
SECOND = b"a1b00000-0000-0000-0000-000000000002"
POWER = b"[  185.000000] reboot: Power down\n"
CHECKPOINT = b"BOTNOTE_PHASE3_APT_CHECKPOINT transaction=" + TX + b" dump=" + DUMP + b"\n" + POWER
APPLIED = b"BOTNOTE_PHASE3_APT_APPLIED transaction=" + TX + b"\n"
SLOT = b"BOTNOTE_PHASE3_APT_SLOT transaction=" + TX + b" local=2026-12-01T04:00 Europe/Paris\n"
RESTART = b"[  300.000000] reboot: Restarting system\n"
KERNEL = b"[    0.000000] Linux version 6.1.0-57-arm64 (builder) #1 synthetic\n"
OLD_KERNEL = KERNEL.replace(b"-57-", b"-56-")
READY = (
    b"BOTNOTE_PHASE3_REBOOT_READY id=" + SECOND + b" transaction=" + TX
    + b" kernel=6.1.0-57-arm64 uptime_cs=11999\n"
)
STABLE = b"BOTNOTE_PHASE3_REBOOT_STABLE id=" + SECOND + b" transaction=" + TX + b" uptime_cs=17999\n"
BOOT = (
    OLD_KERNEL + b"BOTNOTE_PHASE3_REBOOT_BOOT id=" + FIRST + b"\n" + APPLIED + SLOT
    + b"BOTNOTE_PHASE3_REBOOT_REQUEST id=" + FIRST + b" transaction=" + TX + b"\n"
    + RESTART + KERNEL + READY + STABLE
    + b"BOTNOTE_PHASE3_REBOOT_RESUME id=" + SECOND + b" previous=" + FIRST + b" transaction=" + TX + b"\n"
    b"BOTNOTE_PHASE3_REBOOT_CLEANUP id=" + SECOND + b"\n" + POWER
)
RETURN = b"BOTNOTE_PHASE3_APT_RETURN transaction=" + TX + b" dump=" + DUMP + b"\n" + POWER


class RehearsalClockTests(unittest.TestCase):
    def test_dst_and_future_clock(self):
        now = datetime(2026, 10, 24, 21, tzinfo=timezone.utc)
        valid_until = datetime(2026, 10, 26, tzinfo=timezone.utc)
        self.assertEqual(rehearsal_clock(now, valid_until, 360), "2026-10-25T02:54:00")

    def test_cannot_choose_slot_outside_signed_validity(self):
        now = datetime(2026, 11, 30, 21, tzinfo=timezone.utc)
        valid_until = datetime(2026, 12, 1, 3, tzinfo=timezone.utc)
        with self.assertRaises(ValueError):
            rehearsal_clock(now, valid_until, 360)


@unittest.skipUnless(shutil.which("qemu-img"), "qemu-img is unavailable")
class AptCycleTests(unittest.TestCase):
    def setUp(self):
        directory = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.base = directory / "base.qcow2"
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", self.base, "16M"], check=True)
        self.bios = directory / "firmware.fd"
        self.bios.write_bytes(b"fixture firmware")
        self.work = directory / "work"
        self.work.mkdir()
        self.evidence = directory / "evidence"
        self.evidence.mkdir()
        self.media = tuple(directory / f"{stage}.iso" for stage in ("checkpoint", "apply", "return"))
        for image in self.media:
            image.write_bytes(image.name.encode())
        self.drives = []

    def replay(self, records, *, after_boot=None):
        run = subprocess.run

        def run_local(command, **options):
            if command[0] != "qemu-system-aarch64":
                return run(command, **options)
            self.assertEqual(command[command.index("-nic") + 1], "none")
            stage = len(self.drives)
            self.assertEqual("-no-reboot" in command, stage != 1)
            disk = Path(command[command.index("-drive") + 1].split("file=")[1].split(",")[0])
            self.drives.append(disk)
            options["stdout"].write(records[stage])
            if after_boot:
                after_boot(stage, disk)
            return subprocess.CompletedProcess(command, 0)

        with patch("phase3_apt_cycle.subprocess.run", side_effect=run_local):
            run_cycle(self.work, self.evidence, self.base, self.bios, self.media, TX, stage_timeout=10)

    def test_two_boots_and_return_branch_from_same_read_only_checkpoint(self):
        baseline = hashlib.sha256(self.base.read_bytes()).digest()
        self.replay((CHECKPOINT, BOOT, RETURN))
        self.assertEqual([disk.name for disk in self.drives], ["checkpoint.qcow2", "apply.qcow2", "return.qcow2"])
        self.assertEqual(hashlib.sha256(self.base.read_bytes()).digest(), baseline)
        self.assertEqual((self.work / "checkpoint.qcow2").stat().st_mode & 0o222, 0)
        for disk in self.drives[1:]:
            info = subprocess.check_output(["qemu-img", "info", "--output=json", disk])
            self.assertIn(b'"backing-filename": "' + str(self.drives[0]).encode() + b'"', info)
        shutil.rmtree(self.work)
        self.assertEqual((self.evidence / "apply.serial.log").read_bytes(), BOOT)
        self.assertEqual((self.evidence / "return.serial.log").read_bytes(), RETURN)
        self.assertIn("checkpoint.qcow2", (self.evidence / "checkpoint.sha256").read_text())

    def test_premature_checkpoint_poweroff_blocks_apply(self):
        with self.assertRaises(ValueError):
            self.replay((POWER,))
        self.assertEqual(len(self.drives), 1)

    def test_serial_login_prompt_before_proof_does_not_hide_it(self):
        prompt = b"botnote-phase3-lab login: "
        self.replay((prompt + CHECKPOINT, BOOT.replace(APPLIED, prompt + APPLIED), prompt + RETURN))

    def test_prefixed_failure_after_clean_proof_still_blocks(self):
        fail = b"botnote-phase3-lab login: BOTNOTE_PHASE3_APT_FAILED stage=resume\n"
        with self.assertRaisesRegex(ValueError, "two-boot proof invalid"):
            self.replay((CHECKPOINT, BOOT.replace(POWER, fail + POWER), RETURN))

    def test_cloud_init_failure_blocks_apply(self):
        failed = b"[    1.000000] cloud-init[45]: BOTNOTE_PREPARATION_FAILED\n" + CHECKPOINT
        with self.assertRaisesRegex(ValueError, "CHECKPOINT proof invalid"):
            self.replay((failed,))
        self.assertEqual(len(self.drives), 1)

    def test_premature_apply_poweroff_requires_return_but_fails_cycle(self):
        with self.assertRaises(ValueError):
            self.replay((CHECKPOINT, POWER, RETURN))
        self.assertEqual(len(self.drives), 3)

    def test_rejects_missing_late_or_unbound_recovery_evidence_but_returns(self):
        cases = {
            "missing kernel": BOOT.replace(KERNEL, b""),
            "wrong kernel": BOOT.replace(KERNEL, OLD_KERNEL),
            "unchanged kernel": BOOT.replace(OLD_KERNEL, KERNEL),
            "missing readiness": BOOT.replace(READY, b""),
            "missing stability": BOOT.replace(STABLE, b""),
            "duplicate readiness": BOOT.replace(READY, READY + READY),
            "reordered timing": BOOT.replace(READY + STABLE, STABLE + READY),
            "readiness at deadline": BOOT.replace(b"11999", b"12000"),
            "short stability": BOOT.replace(b"17999", b"17998"),
            "clock went backwards": BOOT.replace(b"17999", b"11998"),
            "malformed clock": BOOT.replace(b"11999", b"11.999"),
            "old boot": BOOT.replace(READY, READY.replace(SECOND, FIRST)),
            "wrong transaction": BOOT.replace(STABLE, STABLE.replace(TX, DUMP)),
            "wrong kernel order": BOOT.replace(RESTART + KERNEL, KERNEL + RESTART),
        }
        for scenario, serial in cases.items():
            with self.subTest(scenario=scenario):
                self.drives.clear()
                for path in (*self.work.iterdir(), *self.evidence.iterdir()):
                    path.unlink()
                with self.assertRaisesRegex(ValueError, "two-boot proof invalid"):
                    self.replay((CHECKPOINT, serial, RETURN))
                self.assertEqual(len(self.drives), 3)

    def test_unbound_return_fails_cycle(self):
        with self.assertRaises(ValueError):
            self.replay((CHECKPOINT, BOOT, RETURN.replace(DUMP, TX)))
        self.assertEqual(len(self.drives), 3)

    def test_application_failure_marker_overrides_reboot_proof(self):
        failed = BOOT.replace(POWER, b"BOTNOTE_PHASE3_APT_FAILED stage=resume\n" + POWER)
        with self.assertRaisesRegex(ValueError, "two-boot proof invalid"):
            self.replay((CHECKPOINT, failed, RETURN))
        self.assertEqual(len(self.drives), 3)

    def test_reboot_without_transaction_success_fails(self):
        with self.assertRaisesRegex(ValueError, "two-boot proof invalid"):
            self.replay((CHECKPOINT, BOOT.replace(APPLIED, b""), RETURN))
        self.assertEqual(len(self.drives), 3)

    def test_reboot_outside_0400_slot_fails(self):
        with self.assertRaisesRegex(ValueError, "two-boot proof invalid"):
            self.replay((CHECKPOINT, BOOT.replace(b"T04:00", b"T04:01"), RETURN))
        self.assertEqual(len(self.drives), 3)

    def test_changed_checkpoint_blocks_return(self):
        def change_checkpoint(stage, disk):
            if stage == 1:
                checkpoint = disk.with_name("checkpoint.qcow2")
                checkpoint.chmod(0o600)
                with checkpoint.open("ab") as stream:
                    stream.write(b"changed")

        with self.assertRaisesRegex(ValueError, "checkpoint, backing disk or firmware changed"):
            self.replay((CHECKPOINT, BOOT), after_boot=change_checkpoint)
        self.assertEqual(len(self.drives), 2)

    @unittest.skipUnless(shutil.which("qemu-io"), "qemu-io is unavailable")
    def test_application_write_is_absent_on_return_branch(self):
        def check_disk(stage, disk):
            commands = (
                ("write -P 0x21 0 512",),
                ("read -P 0x21 0 512", "write -P 0x42 0 512"),
                ("read -P 0x21 0 512",),
            )
            for command in commands[stage]:
                output = subprocess.check_output(["qemu-io", "-f", "qcow2", "-c", command, disk])
                self.assertNotIn(b"verification failed", output)

        self.replay((CHECKPOINT, BOOT, RETURN), after_boot=check_disk)
