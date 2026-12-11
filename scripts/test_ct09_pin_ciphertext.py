import hashlib
import os
from pathlib import Path
import tempfile
import unittest

from ct09_pin_ciphertext import Refused, capture


class CaptureTests(unittest.TestCase):
    def test_exact_bytes_survive_path_and_inode_mutation(self):
        with tempfile.TemporaryDirectory() as path:
            a = Path(path) / "archive"
            b = Path(path) / "replacement"
            data = b"sealed fixture"
            a.write_bytes(data)
            # Take a descriptor to the old inode as a competing writer would.
            with a.open("r+b") as previous:
                pinned = capture(a, hashlib.sha256(data).hexdigest())
                b.write_bytes(b"replacement")
                b.replace(a)
                previous.write(b"changed inode")
            self.assertEqual(pinned, data)
            self.assertNotEqual(a.read_bytes(), pinned)
            with self.assertRaises(Refused):
                capture(a, hashlib.sha256(data).hexdigest())

    def test_empty_oversize_fifo_and_symlink_are_rejected(self):
        with tempfile.TemporaryDirectory() as path:
            d = Path(path)
            a = d / "archive"
            a.write_bytes(b"")
            with self.assertRaises(Refused):
                capture(a, hashlib.sha256(b"").hexdigest())
            a.write_bytes(b"large")
            digest = hashlib.sha256(b"large").hexdigest()
            with self.assertRaises(Refused):
                capture(a, digest, limit=1)
            alias = d / "alias"
            alias.symlink_to(a)
            with self.assertRaises(OSError):
                capture(alias, digest)
            fifo = d / "fifo"
            os.mkfifo(fifo)
            with self.assertRaises(Refused):
                capture(fifo, digest)
