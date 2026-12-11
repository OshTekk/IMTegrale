import os
from pathlib import Path
import signal
import subprocess as sp
import sys
import tempfile
import unittest

from ct105_dump_journal import Journal, Refused, encode


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.binding = "a"*64

    def test_operator_death_leaves_durable_incomplete_attempt(self):
        program = '''
import os,signal,sys
from ct105_dump_journal import Journal
with Journal(sys.argv[1], sys.argv[2]) as j:
    j.claim()
    os.kill(os.getpid(),signal.SIGKILL)
'''
        child=sp.run([sys.executable,"-B","-c",program,str(self.root),self.binding],
                     capture_output=True,timeout=5)
        self.assertEqual(child.returncode,-signal.SIGKILL)
        with Journal(self.root,self.binding) as worker:
            self.assertEqual(worker.status(),"INCOMPLETE_NO_PROMOTION")
            with self.assertRaisesRegex(Refused,"ALREADY_USED"):
                worker.claim()

    def test_only_exact_chain_accepted_and_no_second_publish(self):
        with Journal(self.root,self.binding) as j:
            self.assertEqual(j.status(),"NOT_STARTED")
            with self.assertRaisesRegex(Refused,"CLAIM"):
                j.accept("b"*64,"c"*64)
            j.claim()
            j.accept("b"*64,"c"*64)
            self.assertEqual(j.status(),"ARCHIVE_ACCEPTED_RESTORE_STILL_REQUIRED")
            with self.assertRaisesRegex(Refused,"ALREADY_USED"):
                j.accept("d"*64,"e"*64)
        with Journal(self.root,"d"*64) as j:
            with self.assertRaisesRegex(Refused,"CLAIM"):
                j.status()

    def test_partial_or_mismatched_terminal_cannot_advance(self):
        with Journal(self.root,self.binding) as j:
            j.claim()
            dest=self.root/"accepted.json"
            dest.write_text("{")
            dest.chmod(0o600)
            with self.assertRaisesRegex(Refused,"RECORD"):
                j.status()
            with self.assertRaisesRegex(Refused,"ALREADY_USED"):
                j.accept("b"*64,"c"*64)
            dest.write_bytes(encode({"binding":self.binding,"claim":"f"*64,
                                     "archive":"b"*64,"receipt":"c"*64}))
            with self.assertRaisesRegex(Refused,"ACCEPTED_RECORD"):
                j.status()

    def test_untrusted_directory_and_symlink_refused(self):
        self.root.chmod(0o755)
        with self.assertRaisesRegex(Refused,"DIRECTORY"):
            Journal(self.root,self.binding)
        self.root.chmod(0o700)
        os.symlink(self.root/"missing", self.root/"claimed.json")
        with Journal(self.root,self.binding) as j:
            with self.assertRaises(OSError):
                j.status()

    def test_incomplete_claim_cannot_be_accepted_from_new_journal_handle(self):
        with Journal(self.root, self.binding) as first:
            first.claim()
        with Journal(self.root, self.binding) as reopened:
            self.assertEqual(reopened.status(), "INCOMPLETE_NO_PROMOTION")
            with self.assertRaisesRegex(Refused, "CLAIM_OWNER"):
                reopened.accept("b"*64, "c"*64)
            self.assertEqual(reopened.status(), "INCOMPLETE_NO_PROMOTION")
