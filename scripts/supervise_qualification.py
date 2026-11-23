"""Run a local qualification command with a detached owner for its evidence and workspace."""

import argparse
import json
import math
import os
import select
import shutil
import signal
import subprocess
import sys
import time
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

CLEANUP_SECONDS = 1.0


class OutputCapture:
    def __init__(self, pipe, log):
        self.fd = pipe.fileno()
        self.log = log
        self.complete = False

    def pump(self, timeout, extra_fd=None):
        watched = [] if self.complete else [self.fd]
        if extra_fd is not None:
            watched.append(extra_fd)
        ready, _, _ = select.select(watched, [], [], timeout)
        if self.fd in ready:
            chunk = os.read(self.fd, 65536)
            if chunk:
                self.log.write(chunk)
                self.log.flush()
            else:
                self.complete = True

    def finish(self):
        deadline = time.monotonic() + CLEANUP_SECONDS
        while not self.complete:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            self.pump(remaining)
        os.fsync(self.log.fileno())
        return self.complete


def record(journal, event, **fields):
    journal.write(json.dumps({"event": event, "timestamp": datetime.now(UTC).isoformat(), **fields}) + "\n")
    journal.flush()
    os.fsync(journal.fileno())


def launcher_closed(launcher_pipe):
    # The launcher never writes to this pipe. Readability means its writer closed.
    return bool(select.select([launcher_pipe], [], [], 0)[0])


def observe(launcher_pipe, child, deadline, capture):
    # Leave the group leader unreaped until its group has been signaled.
    if hasattr(os, "waitid"):

        def has_exited():
            return os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT | os.WNOHANG) is not None

        return observe_until(launcher_pipe, deadline, has_exited, capture)

    # Older macOS Python builds do not expose waitid.
    with closing(select.kqueue()) as queue:
        try:
            queue.control(
                [
                    select.kevent(
                        child.pid,
                        filter=select.KQ_FILTER_PROC,
                        flags=select.KQ_EV_ADD,
                        fflags=select.KQ_NOTE_EXIT,
                    )
                ],
                0,
            )
        except ProcessLookupError:
            return observe_until(launcher_pipe, deadline, lambda: True, capture)
        return observe_until(launcher_pipe, deadline, lambda: bool(queue.control(None, 1, 0)), capture)


def observe_until(launcher_pipe, deadline, has_exited, capture):
    while True:
        if launcher_closed(launcher_pipe):
            return "launcher_lost"
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return "timed_out"
        if has_exited():
            return "exited"
        capture.pump(min(remaining, 0.05), launcher_pipe)


def stop_group(child):
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except PermissionError:
        # macOS returns EPERM for a group containing only a zombie leader.
        if sys.platform != "darwin":
            child.kill()
            raise
    finally:
        child.wait(timeout=CLEANUP_SECONDS)
    return child.returncode


def group_has_live_members(group):
    try:
        os.killpg(group, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        if sys.platform != "darwin":
            raise
        # In a trusted, same-user group Darwin reports EPERM when only zombies remain.
        return False
    if sys.platform != "linux":
        return True
    # Linux can report a group as present while it contains only unreaped zombies.
    for process in Path("/proc").iterdir():
        if not process.name.isdecimal():
            continue
        try:
            if os.getpgid(int(process.name)) != group:
                continue
            status = (process / "stat").read_bytes().rsplit(b")", 1)[1].split()[0]
        except (FileNotFoundError, ProcessLookupError):
            continue
        if status not in (b"Z", b"X"):
            return True
    return False


def wait_for_group(group):
    deadline = time.monotonic() + CLEANUP_SECONDS
    while group_has_live_members(group):
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.02)
    return True


def monitor_child(child, journal, output, launcher_pipe, deadline):
    outcome = "supervisor_error"
    with child.stdout:
        capture = OutputCapture(child.stdout, output)
        try:
            record(journal, "child_started", child_pid=child.pid)
            outcome = observe(launcher_pipe, child, deadline, capture)
        finally:
            returncode = stop_group(child)
            output_closed = capture.finish()
            group_stopped = wait_for_group(child.pid)
    if outcome == "exited" and returncode < 0:
        outcome = "signaled"
    errors = []
    if not output_closed:
        errors.append({"stage": "cleanup", "reason": "output_still_open"})
    if not group_stopped:
        errors.append({"stage": "cleanup", "reason": "group_still_running"})
    return outcome, returncode, errors


def watch(evidence, launcher_pipe, launcher_pid, command, timeout, verify):
    workspace = evidence / "work"
    started = time.monotonic()
    with (evidence / "supervisor.jsonl").open("x", encoding="utf-8") as journal:
        record(journal, "started", launcher_pid=launcher_pid, supervisor_pid=os.getpid(), timeout=timeout)
        outcome, returncode = "supervisor_error", None
        terminal_proof = False
        process_cleanup_ok = False
        workspace_removed = False
        errors = []
        try:
            workspace.mkdir(mode=0o700)
            process_cleanup_ok = True
            with (evidence / "output.log").open("xb") as output:
                if launcher_closed(launcher_pipe):
                    outcome = "launcher_lost"
                else:
                    deadline = time.monotonic() + timeout
                    child = subprocess.Popen(
                        command,
                        cwd=workspace,
                        start_new_session=True,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                    )
                    process_cleanup_ok = False
                    outcome, returncode, errors = monitor_child(
                        child, journal, output, launcher_pipe, deadline
                    )
                    process_cleanup_ok = not errors
            if process_cleanup_ok and outcome == "exited" and returncode == 0:
                terminal_proof = verify(evidence / "output.log")
        except Exception as error:
            errors.append(
                {
                    "stage": "run",
                    "type": type(error).__name__,
                    "errno": getattr(error, "errno", None),
                }
            )
        finally:
            if process_cleanup_ok:
                try:
                    shutil.rmtree(workspace)
                    workspace_removed = not workspace.exists()
                except OSError as error:
                    errors.append({"stage": "cleanup", "errno": error.errno})
        if outcome == "exited" and launcher_closed(launcher_pipe):
            outcome = "launcher_lost"
        cleanup_ok = process_cleanup_ok and workspace_removed
        passed = outcome == "exited" and returncode == 0 and terminal_proof and cleanup_ok and not errors
        record(
            journal,
            "finished",
            outcome=outcome,
            verdict="pass" if passed else "fail",
            cleanup_ok=cleanup_ok,
            workspace_removed=workspace_removed,
            terminal_proof=terminal_proof,
            elapsed_s=round(time.monotonic() - started, 6),
            errors=errors,
            exit_code=returncode if returncode is not None and returncode >= 0 else None,
            signal=-returncode if returncode is not None and returncode < 0 else None,
        )
    return 0 if passed else 1


def supervise(evidence, command, timeout, verify):
    evidence = evidence.absolute()
    evidence.mkdir(mode=0o700)
    launcher_pid = os.getpid()
    read_pipe, write_pipe = os.pipe()
    try:
        supervisor = os.fork()
    except OSError:
        os.close(read_pipe)
        os.close(write_pipe)
        raise
    if supervisor == 0:
        os.close(write_pipe)
        status = 1
        try:
            os.setsid()
            with open(os.devnull, "r+b", buffering=0) as null:
                for fd in (0, 1, 2):
                    os.dup2(null.fileno(), fd)
            status = watch(evidence, read_pipe, launcher_pid, command, timeout, verify)
        finally:
            os._exit(status)
    os.close(read_pipe)
    try:
        status = os.waitstatus_to_exitcode(os.waitpid(supervisor, 0)[1])
        return 0 if status == 0 else 1
    finally:
        os.close(write_pipe)


def positive_timeout(value):
    timeout = float(value)
    if not math.isfinite(timeout) or timeout <= 0:
        raise argparse.ArgumentTypeError("timeout must be finite and positive")
    return timeout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--timeout", required=True, type=positive_timeout)
    parser.add_argument("--terminal", required=True, help="exact, newline-terminated success line")
    options, command = parser.parse_known_args()
    if len(command) < 2 or command[0] != "--":
        parser.error("a qualification command must follow --")
    if not options.terminal or "\n" in options.terminal or "\r" in options.terminal:
        parser.error("terminal evidence must be a single non-empty line")
    required_line = options.terminal.encode()

    def verify(path):
        with path.open("rb") as output:
            return any(line.endswith(b"\n") and line.rstrip(b"\r\n") == required_line for line in output)

    return supervise(options.evidence, command[1:], options.timeout, verify)


if __name__ == "__main__":
    raise SystemExit(main())
