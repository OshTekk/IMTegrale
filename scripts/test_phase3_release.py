import tempfile
import unittest
from pathlib import Path

from phase3_release import select_release


class Phase3ProofTests(unittest.TestCase):
    def test_requires_all_phase3_records_including_rollback_selection(self):
        from boot_release_0033 import PHASE3_RECORDS, phase3_records_complete

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'console.log'
            output.write_bytes(b'\n'.join(PHASE3_RECORDS) + b'\n')
            self.assertTrue(phase3_records_complete(output))
            output.write_bytes(b'\n'.join(PHASE3_RECORDS[:-1]) + b'\n')
            self.assertFalse(phase3_records_complete(output))

    def test_refuses_unterminated_and_out_of_order_records(self):
        from boot_release_0033 import PHASE3_RECORDS, phase3_records_complete

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'console.log'
            output.write_bytes(b'\n'.join(PHASE3_RECORDS))
            self.assertFalse(phase3_records_complete(output))
            output.write_bytes(b'\n'.join(reversed(PHASE3_RECORDS)) + b'\n')
            self.assertFalse(phase3_records_complete(output))


class ReleaseSelectionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.old = self.release('0029')
        self.new = self.release('0033')
        (self.root / 'runtime').symlink_to('current/runtime')

    def release(self, name):
        release = self.root / 'releases' / name
        for component in ('source', 'frontend', 'runtime'):
            (release / component).mkdir(parents=True)
        return release

    def test_promotion_and_return_use_one_link(self):
        alias = self.root / 'runtime'
        inode = alias.lstat().st_ino
        for release in (self.old, self.new, self.old):
            select_release(self.root, release.name)
            self.assertEqual((self.root / 'current').resolve(), release.resolve())
            self.assertEqual(alias.resolve(), (release / 'runtime').resolve())
            self.assertEqual(alias.lstat().st_ino, inode)

    def test_incomplete_candidate_leaves_selection_intact(self):
        select_release(self.root, self.old.name)
        (self.new / 'runtime').rmdir()
        with self.assertRaises(ValueError):
            select_release(self.root, self.new.name)
        self.assertEqual((self.root / 'current').resolve(), self.old.resolve())

    def test_refuses_release_outside_the_store(self):
        select_release(self.root, self.old.name)
        (self.root / 'releases' / 'external').symlink_to(self.new)
        with self.assertRaises(ValueError):
            select_release(self.root, 'external')
        with self.assertRaises(ValueError):
            select_release(self.root, '../releases/0033')
        self.assertEqual((self.root / 'current').resolve(), self.old.resolve())

    def test_refuses_runtime_from_another_release(self):
        select_release(self.root, self.old.name)
        (self.new / 'runtime').rmdir()
        (self.new / 'runtime').symlink_to(self.old / 'runtime')
        with self.assertRaises(ValueError):
            select_release(self.root, self.new.name)
        self.assertEqual((self.root / 'current').resolve(), self.old.resolve())
