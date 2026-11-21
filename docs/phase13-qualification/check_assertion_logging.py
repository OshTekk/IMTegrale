"""Exercise the guest's assertion logging without its services or network."""

import os
from pathlib import Path
import subprocess
import sys
import unittest


SUPPORT = Path(os.environ["BOTNOTE_QUALIFICATION_SUPPORT"]).resolve()

QUEUE_STUBS = """
source "$1/assertions.sh"
source "$1/queues.sh"
mode=$2
sql() {
    case "$3" in
        *"'succeeded' AND attempts=1"*)
            if test "$mode" = sql-error; then
                printf '2\n'
                return 7
            fi
            printf '2\n'
            ;;
        *sync_requests*)
            if test "$mode" = sync-failure; then printf 'failed\n'; else printf 'succeeded\n'; fi
            ;;
        *last_status*)
            if test "$mode" = calendar-failure; then printf 'error\n'; else printf 'success\n'; fi
            ;;
        *calendar_events*) printf '1\n' ;;
        *notification_outbox*) printf '2\n' ;;
        *"status='queued'"*) printf '0\n' ;;
        *"ORDER BY"*) printf 'synthetic evidence\n' ;;
        *) return 9 ;;
    esac
}
grep() {
    if [[ "$*" == *sendMessage* ]]; then
        if test "$mode" = log-error; then return 2; fi
        if test "$mode" = duplicate && test "$scheduler_started" = yes; then
            printf '2\n'
            return
        fi
    fi
    printf '1\n'
}
scheduler_started=no
systemctl() {
    case "$*" in
        'start botnote-scheduler.service') scheduler_started=yes ;;
        'is-active --quiet botnote-scheduler.service') test "$scheduler_started" = yes ;;
        *) return 9 ;;
    esac
}
sleep() { :; }
cat() { printf 'synthetic portal evidence\n'; }
SECONDS=200
if test "$mode" = deadline; then start=80; else start=200; fi
queue_restored_assertions "$start"
"""


class AssertionLoggingTest(unittest.TestCase):
    def run_queue(self, mode):
        return subprocess.run(
            ["bash", "-eu", "-o", "pipefail", "-c", QUEUE_STUBS, "bash", str(SUPPORT), mode],
            capture_output=True, text=True, check=False,
        )

    def test_restored_queue_success_logs_all_terminal_evidence(self):
        result = self.run_queue("ok")
        self.assertEqual(result.returncode, 0, result.stderr)
        expected = [
            "jobs.succeeded-once",
            "sync.request-succeeded",
            "calendar.subscription-succeeded",
            "calendar.one-event",
            "pass.one-export",
            "calendar.one-fetch",
            "outbox.telegram-before-scheduler",
            "scheduler.start",
            "scheduler.active",
            "outbox.telegram-after-scheduler",
            "outbox.delivery-states",
            "jobs.no-queued-or-running",
            "elapsed.under-120s",
        ]
        lines = result.stdout.splitlines()
        for identifier in expected:
            start = lines.index(f"BOTNOTE_ASSERT_START id=restore.{identifier}")
            end = lines.index(f"BOTNOTE_ASSERT_PASS id=restore.{identifier}")
            self.assertLess(start, end)
        self.assertIn("BOTNOTE_0029_QUEUES_OK", result.stdout)

    def test_failure_names_first_assertion_and_blocks_terminal_marker(self):
        for mode, identifier, status in [
            ("sync-failure", "sync.request-succeeded", 1),
            ("calendar-failure", "calendar.subscription-succeeded", 1),
            ("sql-error", "jobs.succeeded-once", 7),
            ("deadline", "jobs.succeeded-once", 1),
            ("duplicate", "outbox.telegram-after-scheduler", 1),
            ("log-error", "outbox.telegram-before-scheduler", 2),
        ]:
            with self.subTest(mode=mode):
                result = self.run_queue(mode)
                self.assertEqual(result.returncode, status, result.stderr)
                self.assertIn(f"BOTNOTE_ASSERT_START id=restore.{identifier}\n", result.stdout)
                self.assertNotIn(f"BOTNOTE_ASSERT_PASS id=restore.{identifier}\n", result.stdout)
                self.assertIn(f"BOTNOTE_ASSERT_FAIL id=restore.{identifier} exit={status}\n", result.stderr)
                self.assertNotIn("BOTNOTE_0029_QUEUES_OK", result.stdout)

    def test_restore_budget_excludes_120_seconds(self):
        result = subprocess.run(
            ["bash", "-eu", "-c", 'source "$1/assertions.sh"\n'
             'SECONDS=119\nwithin_restore_budget 0\n'
             'SECONDS=120\nif within_restore_budget 0; then exit 1; fi',
             "bash", str(SUPPORT)],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_python_logs_errors_without_exposing_exception_contents(self):
        result = subprocess.run(
            [sys.executable, "-O", "-B", "-c",
             "import sys\nfrom assertions import assertion, require\n"
             "with assertion('probe.success'): require(True)\n"
             "with assertion('probe.failure'): raise ValueError(sys.argv[1])\n",
             "sentinel-private-value"],
            cwd=SUPPORT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout.splitlines(), [
            "BOTNOTE_ASSERT_START id=probe.success",
            "BOTNOTE_ASSERT_PASS id=probe.success",
            "BOTNOTE_ASSERT_START id=probe.failure",
            "BOTNOTE_ASSERT_FAIL id=probe.failure error=ValueError",
        ])
        self.assertNotIn("sentinel-private-value", result.stdout + result.stderr)

    def test_python_predicate_stays_active_under_optimization(self):
        result = subprocess.run(
            [sys.executable, "-O", "-B", "-c",
             "from assertions import assertion, require\n"
             "with assertion('probe.predicate'): require(False)\n"],
            cwd=SUPPORT, capture_output=True, text=True, check=False,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("BOTNOTE_ASSERT_FAIL id=probe.predicate error=AssertionError", result.stdout)


if __name__ == "__main__":
    unittest.main()
