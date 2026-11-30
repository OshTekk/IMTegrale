import csv
import io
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
