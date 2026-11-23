import json
import os
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/supervise_qualification.py"
OFFLINE_SCRIPT = SCRIPT.with_name("boot_qualification_offline.py")
WAITING = (
    "from pathlib import Path; Path('overlay').touch(); print('WAITING', flush=True); "
    "import time; time.sleep(60)"
)


class QualificationTest(unittest.TestCase):
    def setUp(self):
        root = os.environ.get("BOTNOTE_SUPERVISION_EVIDENCE_ROOT")
        if root:
            self.directory = Path(tempfile.mkdtemp(prefix=f"{self._testMethodName}-", dir=root))
        else:
            temporary = tempfile.TemporaryDirectory()
            self.addCleanup(temporary.cleanup)
            self.directory = Path(temporary.name)
        self.evidence = self.directory / "evidence"

    def start(self, code, timeout=5):
        return self.start_command([sys.executable, "-c", code], timeout)

    def start_command(self, command, timeout=5):
        process = subprocess.Popen(
            [
                sys.executable,
                str(SCRIPT),
                str(self.evidence),
                "--timeout",
                str(timeout),
                "--terminal",
                "QUALIFIED",
                "--",
                *command,
            ]
        )
        self.addCleanup(self.stop, process)
        return process

    @staticmethod
    def stop(process):
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)

    def wait_for(self, predicate):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            result = predicate()
            if result:
                return result
            time.sleep(0.02)
        self.fail("Timed out waiting for persisted evidence")

    def events(self):
        path = self.evidence / "supervisor.jsonl"
        if not path.exists():
            return []
        lines = path.read_text().splitlines(keepends=True)
        return [json.loads(line) for line in lines if line.endswith("\n")]

    def assert_terminal(self, outcome, verdict, **details):
        event = self.wait_for(lambda: next((e for e in self.events() if e["event"] == "finished"), None))
        self.assertEqual(event["outcome"], outcome)
        self.assertEqual(event["verdict"], verdict)
        self.assertTrue(event["cleanup_ok"])
        for key, value in details.items():
            self.assertEqual(event[key], value)
        events = self.events()
        self.assertEqual([e["event"] for e in events], ["started", "child_started", "finished"])
        for entry in events:
            self.assertEqual(datetime.fromisoformat(entry["timestamp"]).utcoffset().total_seconds(), 0)
        self.assertFalse((self.evidence / "work").exists())
        with self.assertRaises(ProcessLookupError):
            os.kill(events[1]["child_pid"], 0)
        return event

    def test_clean_exit_requires_explicit_terminal_line(self):
        child = self.start("from pathlib import Path; Path('overlay').touch(); print('QUALIFIED')")
        self.assertEqual(child.wait(timeout=5), 0)
        self.assert_terminal("exited", "pass", exit_code=0, terminal_proof=True)

    def test_clean_exit_with_marker_inside_diagnostic_fails(self):
        child = self.start("print('diagnostic: QUALIFIED')")
        self.assertNotEqual(child.wait(timeout=5), 0)
        self.assert_terminal("exited", "fail", exit_code=0, terminal_proof=False)

    def test_incomplete_terminal_line_fails(self):
        child = self.start("print('QUALIFIED', end='')")
        self.assertNotEqual(child.wait(timeout=5), 0)
        self.assert_terminal("exited", "fail", exit_code=0, terminal_proof=False)

    def test_spawn_failure_removes_workspace(self):
        launcher = self.start_command([str(self.directory / "missing-command")])
        self.assertNotEqual(launcher.wait(timeout=5), 0)
        events = self.events()
        self.assertEqual([event["event"] for event in events], ["started", "finished"])
        self.assertEqual(events[-1]["outcome"], "supervisor_error")
        self.assertEqual(events[-1]["verdict"], "fail")
        self.assertTrue(events[-1]["cleanup_ok"])
        self.assertFalse((self.evidence / "work").exists())

    def test_nonzero_exit_with_terminal_line_fails(self):
        child = self.start("print('QUALIFIED'); raise SystemExit(7)")
        self.assertNotEqual(child.wait(timeout=5), 0)
        self.assert_terminal("exited", "fail", exit_code=7)

    def test_signal_is_distinct_from_exit_status(self):
        child = self.start(
            "import os, signal; print('QUALIFIED', flush=True); os.kill(os.getpid(), signal.SIGTERM)"
        )
        self.assertNotEqual(child.wait(timeout=5), 0)
        self.assert_terminal("signaled", "fail", signal=signal.SIGTERM)

    def test_deadline_during_wait(self):
        child = self.start(WAITING, timeout=0.5)
        self.assertNotEqual(child.wait(timeout=5), 0)
        self.assert_terminal("timed_out", "fail")
        self.assertEqual((self.evidence / "output.log").read_text(), "WAITING\n")

    def descendant(self, silent=False):
        fifo = self.directory / "descendant-fifo"
        os.mkfifo(fifo)
        self.addCleanup(fifo.unlink)
        read_fd = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, read_fd)
        descendant_ready = self.directory / "descendant-ready"
        descendant = (
            f"from pathlib import Path; Path({str(descendant_ready)!r}).touch(); import time; time.sleep(60)"
        )
        redirect = ", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL" if silent else ""
        spawn = (
            "import os, subprocess, sys; "
            f"writer = os.open({str(fifo)!r}, os.O_WRONLY); "
            f"subprocess.Popen([sys.executable, '-c', {descendant!r}], pass_fds=(writer,){redirect}); "
            "os.close(writer); "
        )
        return spawn, read_fd, descendant_ready

    def assert_descendant_stopped(self, read_fd):
        self.assertTrue(select.select([read_fd], [], [], 0)[0])
        self.assertEqual(os.read(read_fd, 1), b"")

    def test_launcher_disappears_during_wait(self):
        spawn, read_fd, descendant_ready = self.descendant()
        launcher = self.start(spawn + WAITING, timeout=15)
        output = self.evidence / "output.log"
        self.wait_for(
            lambda: descendant_ready.exists() and output.exists() and "WAITING" in output.read_text()
        )
        self.assertFalse(select.select([read_fd], [], [], 0)[0])
        launcher.kill()
        self.assertEqual(launcher.wait(timeout=5), -signal.SIGKILL)
        event = self.assert_terminal("launcher_lost", "fail")
        self.assertEqual(event["signal"], signal.SIGKILL)
        self.assert_descendant_stopped(read_fd)

    def test_normal_exit_cleans_remaining_group_members(self):
        spawn, read_fd, ready = self.descendant(silent=True)
        launcher = self.start(
            spawn
            + (
                "from pathlib import Path\nimport time\n"
                f"while not Path({str(ready)!r}).exists():\n    time.sleep(0.02)\n"
                "print('QUALIFIED')\n"
            )
        )
        self.assertEqual(launcher.wait(timeout=5), 0)
        self.assert_terminal("exited", "pass", exit_code=0)
        self.assert_descendant_stopped(read_fd)

    def test_open_output_from_detached_descendant_blocks_success_and_workspace_removal(self):
        ready = self.directory / "detached-pid"
        descendant = (
            "import os, time; from pathlib import Path; "
            f"Path({str(ready)!r}).write_text(str(os.getpid())); time.sleep(60)"
        )
        launcher = self.start(
            "import subprocess, sys, time\nfrom pathlib import Path\nPath('overlay').touch()\n"
            f"subprocess.Popen([sys.executable, '-c', {descendant!r}], start_new_session=True)\n"
            f"while not Path({str(ready)!r}).exists():\n    time.sleep(0.02)\n"
            "print('QUALIFIED')\n"
        )
        pid = self.wait_for(lambda: ready.exists() and ready.read_text())
        self.addCleanup(shutil.rmtree, self.evidence / "work", ignore_errors=True)
        self.addCleanup(os.kill, int(pid), signal.SIGKILL)
        self.assertNotEqual(launcher.wait(timeout=7), 0)
        event = self.events()[-1]
        self.assertEqual(event["event"], "finished")
        self.assertEqual(event["outcome"], "exited")
        self.assertEqual(event["verdict"], "fail")
        self.assertFalse(event["cleanup_ok"])
        self.assertEqual(event["errors"], [{"stage": "cleanup", "reason": "output_still_open"}])
        self.assertTrue((self.evidence / "work/overlay").is_file())

    def start_offline(self, ending):
        # Both commands are private stubs. The emulator stub emits only synthetic serial lines.
        binaries = self.directory / "bin"
        binaries.mkdir()
        for name, script in {
            "qemu-img": (
                'case "$1" in create) touch guest.qcow2;; resize) test -f guest.qcow2;; *) exit 9;; esac'
            ),
            "qemu-system-aarch64": (
                "test -f guest.qcow2 || exit 9\n"
                "case \" $* \" in *' -nic none '*' -monitor none -no-reboot '*) ;; *) exit 9;; esac\n"
                "printf '%s\\r\\n' 'BOTNOTE_ISOLATION_OK' 'BOTNOTE_RUNTIME_OK revision=0029' "
                "'BOTNOTE_RUNTIME_OK revision=0032' "
                "'[  667.331091] cloud-init[535]: BOTNOTE_MIGRATION_OK revision=0032 seconds=0.498' "
                "'BOTNOTE_RESTORE_OK revision=0029 seconds=8' 'BOTNOTE_S01_S09_GUEST_OK' "
                "'BOTNOTE_APPLICATION_CLEANUP_OK' 'BOTNOTE_DATABASE_CLEANUP_OK'\n" + ending
            ),
        }.items():
            path = binaries / name
            path.write_text(f"#!/bin/sh\n{script}\n")
            path.chmod(0o700)
        image, seed, bios = (self.directory / name for name in ("base.qcow2", "seed.iso", "bios.fd"))
        for path in (image, seed, bios):
            path.touch()
        process = subprocess.Popen(
            [
                sys.executable,
                str(OFFLINE_SCRIPT),
                str(self.evidence),
                "--base",
                str(image),
                "--seed",
                str(seed),
                "--bios",
                str(bios),
                "--timeout",
                "5",
            ],
            env={**os.environ, "PATH": f"{binaries}{os.pathsep}{os.environ['PATH']}"},
        )
        self.addCleanup(self.stop, process)
        return process

    def test_offline_launcher_accepts_explicit_guest_shutdown(self):
        launcher = self.start_offline("printf '%s\\r\\n' '[  718.123456] reboot: Power down'")
        self.assertEqual(launcher.wait(timeout=5), 0)
        self.assert_terminal("exited", "pass", exit_code=0, terminal_proof=True)

    def test_offline_launcher_rejects_missing_guest_shutdown(self):
        launcher = self.start_offline("printf '%s\\n' 'diagnostic: reboot: Power down'")
        self.assertNotEqual(launcher.wait(timeout=5), 0)
        self.assert_terminal("exited", "fail", exit_code=0, terminal_proof=False)

    def test_offline_launcher_rejects_assertion_failure_with_shutdown(self):
        launcher = self.start_offline(
            "printf '%s\\n' 'BOTNOTE_ASSERT_FAIL final-check' '[  718.123456] reboot: Power down'"
        )
        self.assertNotEqual(launcher.wait(timeout=5), 0)
        self.assert_terminal("exited", "fail", exit_code=0, terminal_proof=False)


if __name__ == "__main__":
    unittest.main()
