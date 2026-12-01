import csv
import io
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from phase3_apt_fixture import AdmissionGate
from phase3_apt_guest import check_simulation


FIELDS = ("action", "package", "architecture", "installed_version", "target_version")


class GuestAdmissionTests(unittest.TestCase):
    def setUp(self):
        table = io.StringIO(
            "\t".join(FIELDS) + "\nupgrade\tliba\tarm64\t1\t2\ninstall\tfirmware\tall\t\t3\n"
        )
        self.transaction = list(csv.DictReader(table, delimiter="\t"))
        self.simulation = (
            "Inst liba [1] (2 Debian-Security [arm64])\n"
            "Conf liba (2 Debian-Security [arm64])\n"
            "Inst firmware (3 Debian [all])\n"
            "Conf firmware (3 Debian [all])\n"
        )

    def test_exact_package_actions(self):
        check_simulation(self.transaction, self.simulation)

    def test_version_architecture_removal_duplicate_and_missing_configure_are_rejected(self):
        cases = (
            self.simulation.replace("[1]", "[0]"),
            self.simulation.replace("(2 ", "(5 "),
            self.simulation.replace("[all]", "[arm64]"),
            self.simulation + "Remv obsolete [1]\n",
            self.simulation + self.simulation,
            self.simulation.replace("Conf firmware (3 Debian [all])\n", ""),
        )
        for value in cases:
            with self.subTest(value=value), self.assertRaises(ValueError):
                check_simulation(self.transaction, value)


class AdmissionGateTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_read_only_health_enters_application(self):
        requests = []
        statuses = []

        async def app(scope, receive, send):
            requests.append(scope["path"])

        async def send(message):
            if message["type"] == "http.response.start":
                statuses.append(message["status"])

        with TemporaryDirectory() as directory:
            closed = Path(directory) / "closed"
            for path, method in (("/api/auth/login", "POST"), ("/health/live", "POST"), ("/health/ready", "GET")):
                await AdmissionGate(app, closed)({"type": "http", "path": path, "method": method}, None, send)
            self.assertEqual(statuses, [503, 503, 503])
            self.assertEqual(requests, [])
            closed.touch()
            await AdmissionGate(app, closed)({"type": "http", "path": "/health/ready", "method": "GET"}, None, send)
        self.assertEqual(requests, ["/health/ready"])


class GuestResumeTests(unittest.TestCase):
    def run_resume(self, scenario):
        script = Path(__file__).with_name("phase3_apt_actions.sh").read_text()
        functions = script.split("\nverify_health() {", 1)[1].split("\nstart_fixture() {", 1)[0]
        functions = ("verify_health() {" + functions).replace(
            "/usr/bin/python3", "guest_python",
        ).replace("/run/botnote-phase3-fixture.log", '"$state/fixture.log"')
        with TemporaryDirectory() as temporary:
            fixture = r'''
set -Eeuo pipefail
state=$1
scenario=$2
root=$state/root
support=$state
proof=$state
socket=fixture
web=fixture-web
calendar=fixture-calendar
boot=second
transaction=synthetic
mkdir -p "$root/releases/0029/bin"
# The runtime symlink resolves through the fixture's current release.
ln -s . "$root/releases/0029/runtime"
ln -s releases/0029 "$root/current"
ln -s current/runtime "$root/runtime"
printf '#!/bin/sh\nprintf "fixture-cert\\n"\n' > "$root/runtime/bin/python"
chmod +x "$root/runtime/bin/python"
printf 'first\nsynthetic\n2026-12-01T04:00\n' > "$state/reboot-request"
printf 'first\n' > "$state/applied-boot"
printf 'fixture\n' > "$state/witness"
printf 'cluster\n' > "$state/cluster-id"
printf 'calendar fetched\n' > "$state/fixture.log"
mkdir "$state/apt"
if [[ $scenario == deadline ]]; then printf 11900; else printf 9000; fi > "$state/clock"
printf '0\n' > "$state/health-count"

events=$state/events
touch "$events"
serial() { printf '%s\n' "$*" | tee -a "$events"; }
has_ready() { grep -q '^BOTNOTE_PHASE3_REBOOT_READY ' "$events"; }
uptime() { cat "$state/clock"; }
sleep() { printf '%s\n' "$(( $(uptime) + $1 * 100 ))" > "$state/clock"; }
quiescent_for_apt() { isolated; }
isolated() {
    printf 'guard uptime_cs=%s\n' "$(uptime)"
    if [[ $scenario == guard-lost ]] && has_ready; then return 1; fi
}
expected_kernel() { printf '6.1.0-57-arm64\n'; }
uname() { expected_kernel; }
unit_state() {
    case "$1" in fixture-web|fixture-calendar) printf 'active\n';; *) printf 'inactive\n';; esac
}
dpkg() { :; }
apt-get() { :; }
guest_python() { :; }
start_database() { :; }
assert_quiet() { :; }
witness() { cat "$state/witness"; }
start_fixture() { :; }
stop_database() { :; }
umount() { :; }
ip() { :; }
journalctl() { printf 'Finished reboot\n'; }
systemctl() { :; }
curl() {
    case "${*: -1}" in
        */health/live)
            count=$(( $(cat "$state/health-count") + 1 ))
            printf '%s\n' "$count" > "$state/health-count"
            printf 'health uptime_cs=%s\n' "$(uptime)" >&2
            if [[ $scenario == health-down ]] ||
               { [[ $scenario == health-changed ]] && (( count > 1 )); } ||
               { [[ $scenario == health-lost ]] && has_ready; }; then
                printf 503
                return
            fi
            printf 200
            ;;
        */health/ready) printf 200 ;;
        */api/auth/login) printf 503 ;;
        *) return 2 ;;
    esac
}
sql() {
    case "$2" in
        *pg_control_system*) printf cluster ;;
        *runtime_heartbeats*)
            [[ $2 == *"state='ok'"* && $2 == *pg_postmaster_start_time* && $2 == *"45 seconds"* ]] || return 2
            printf 'heartbeat uptime_cs=%s\n' "$(uptime)" >&2
            if [[ $scenario == missing-heartbeat ]]; then return; fi
            if [[ $scenario == stale-heartbeat ]] ||
               { [[ $scenario == deadline ]] && (( $(uptime) < 12000 )); } ||
               { [[ $scenario == heartbeat-lost ]] && has_ready; }; then
                printf 0
            else
                printf 1
            fi
            ;;
        *"status ||"*) printf 'succeeded:1' ;;
        *durable_jobs*) printf 'succeeded' ;;
        *calendar_subscriptions*) printf success ;;
        *calendar_events*) printf 1 ;;
        *) return 2 ;;
    esac
}
'''
            functions = functions.split("\nboot_uptime_cs() {", 1)
            resume = functions[1].split("\nresume() {", 1)[1]
            harness = fixture + functions[0] + "\nboot_uptime_cs() { uptime; }\nresume() {" + resume
            return subprocess.run(
                ["bash", "-c", harness + "\nresume\n", "fixture", temporary, scenario],
                capture_output=True, text=True, timeout=15, check=False,
            )

    def test_guest_requires_readiness_by_the_kernel_deadline(self):
        for scenario in ("missing-heartbeat", "stale-heartbeat", "health-down", "health-changed", "deadline"):
            with self.subTest(scenario=scenario):
                result = self.run_resume(scenario)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("BOTNOTE_PHASE3_REBOOT_READY", result.stdout)

    def test_guest_continues_to_check_guard_health_and_heartbeat_until_stable(self):
        for scenario in ("guard-lost", "health-lost", "heartbeat-lost"):
            with self.subTest(scenario=scenario):
                result = self.run_resume(scenario)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("BOTNOTE_PHASE3_REBOOT_READY", result.stdout)
                self.assertNotIn("BOTNOTE_PHASE3_REBOOT_STABLE", result.stdout)

    def test_guest_emits_stability_only_after_sixty_seconds_of_probes(self):
        result = self.run_resume("healthy")
        self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
        self.assertIn("kernel=6.1.0-57-arm64 uptime_cs=9000", result.stdout)
        self.assertIn("BOTNOTE_PHASE3_REBOOT_STABLE id=second transaction=synthetic uptime_cs=15000", result.stdout)
        for marker, output in (
            ("guard", result.stdout), ("health", result.stderr), ("heartbeat", result.stderr),
        ):
            with self.subTest(probe=marker):
                for uptime in range(9000, 15001, 200):
                    self.assertIn(f"{marker} uptime_cs={uptime}", output)
