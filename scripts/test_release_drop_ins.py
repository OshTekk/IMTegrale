"""Replay the drop-in assertions from two ISO payloads without systemd or a VM."""

import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

WEB = 'botnote-web.service'
SOCKET = 'botnote-web.socket'
WORKER = 'botnote-sync-worker.service'
PROBE = f'/etc/systemd/system/{WEB}.d/qualification-probe.conf'
WEB_TUPLE = f'/run/systemd/system/{WEB}.d/phase3-tuple.conf'
WORKER_TUPLE = f'/run/systemd/system/{WORKER}.d/phase3-tuple.conf'
HISTORICAL = (PROBE, '', '')
PHASE3 = (f'{WEB_TUPLE} {PROBE}', '', WORKER_TUPLE)


class DropInTests(unittest.TestCase):
    historical = None
    phase3 = None

    @classmethod
    def setUpClass(cls):
        if cls.historical is None or cls.phase3 is None:
            raise unittest.SkipTest('run this script with the historical and Phase 3 ISO paths')

    def inspect(self, directory, paths, failed_unit=None, query_failure=''):
        result = subprocess.run(
            ['bash', '-c', '''
set -euo pipefail
web_paths=$1 socket_paths=$2 worker_paths=$3 query_failure=$4
systemctl() {
    if [[ $2 == "$query_failure" && $3 == --property=DropInPaths ]]; then
        return 7
    fi
    case "$*" in
        'show botnote-web.service --property=MainPID --value') echo 101 ;;
        'show botnote-sync-worker.service --property=MainPID --value') echo 102 ;;
        'show botnote-web.service --property=DropInPaths --value') echo "$web_paths" ;;
        'show botnote-web.socket --property=DropInPaths --value') echo "$socket_paths" ;;
        'show botnote-sync-worker.service --property=DropInPaths --value') echo "$worker_paths" ;;
        *) return 2 ;;
    esac
}
readlink() {
    case "$1" in
        /proc/101/ns/net) echo 'net:[2]' ;;
        /proc/102/ns/net|/proc/1/ns/net) echo 'net:[1]' ;;
        *) return 2 ;;
    esac
}
# Stop at the first credential check, outside the scope of this replay.
find() { return 9; }
source ./inspect.sh
''', 'drop-ins', *paths, query_failure],
            cwd=directory, text=True, capture_output=True,
        )
        output = result.stdout + result.stderr
        for unit in (WEB, SOCKET, WORKER):
            assertion = f'id=candidate.inspect.drop-ins.{unit}'
            if unit == failed_unit:
                status = 7 if query_failure else 1
                self.assertIn(f'BOTNOTE_ASSERT_FAIL {assertion} exit={status}\n', output)
                self.assertEqual(result.returncode, status, output)
                self.assertNotIn('id=candidate.inspect.web-credential-names', output)
                return
            self.assertIn(f'BOTNOTE_ASSERT_PASS {assertion}\n', output)
        self.assertIn('BOTNOTE_ASSERT_FAIL id=candidate.inspect.web-credential-names exit=9\n', output)
        self.assertEqual(result.returncode, 9, output)

    def test_historical_exact_paths(self):
        self.inspect(self.historical, HISTORICAL)

    def test_phase3_observed_paths(self):
        self.inspect(self.phase3, PHASE3)

    def test_rejects_each_unexpected_list(self):
        for directory, expected in ((self.historical, HISTORICAL), (self.phase3, PHASE3)):
            for index, unit in enumerate((WEB, SOCKET, WORKER)):
                variants = [f'{expected[index]} /run/unexpected.conf'.strip()]
                if expected[index]:
                    variants.extend(('', f'{expected[index]} {expected[index]}'))
                if directory == self.phase3 and unit == WEB:
                    variants.extend((PROBE, WEB_TUPLE, f'{PROBE} {WEB_TUPLE}'))
                for value in variants:
                    with self.subTest(media=directory.name, unit=unit, value=value):
                        paths = list(expected)
                        paths[index] = value
                        self.inspect(directory, paths, failed_unit=unit)

    def test_failed_systemctl_is_not_an_empty_list(self):
        for directory, expected in ((self.historical, HISTORICAL), (self.phase3, PHASE3)):
            with self.subTest(media=directory.name):
                self.inspect(directory, expected, failed_unit=SOCKET, query_failure=SOCKET)


def extract_inspector(iso, directory):
    directory.mkdir()
    with (directory / 'payload.tar').open('w+b') as payload:
        subprocess.run(['bsdtar', '-xOf', iso, 'payload.tar'], stdout=payload, check=True)
        payload.seek(0)
        with tarfile.open(fileobj=payload) as archive:
            for name in ('inspect.sh', 'assertions.sh'):
                (directory / name).write_bytes(archive.extractfile(f'./{name}').read())


if __name__ == '__main__':
    if len(sys.argv) < 3:
        raise SystemExit('Usage: test_release_drop_ins.py HISTORICAL_ISO PHASE3_ISO [TEST ...]')
    with tempfile.TemporaryDirectory() as temporary:
        DropInTests.historical = Path(temporary) / 'historical'
        DropInTests.phase3 = Path(temporary) / 'phase3'
        extract_inspector(sys.argv[1], DropInTests.historical)
        extract_inspector(sys.argv[2], DropInTests.phase3)
        unittest.main(argv=sys.argv[:1] + sys.argv[3:])
