"""Small-archive restore witness. No target selection or production entry point."""

import hashlib
import hmac
import os
import re
import stat
import subprocess as sp


class Refused(ValueError):
    """No restoration proof may be issued."""


def capture(path, digest, *, limit=32 * 1024**2):
    """Read exact sealed bytes into memory, not a path or a mutable handle."""
    if type(digest) is not str or re.fullmatch(r"[a-f0-9]{64}", digest) is None:
        raise Refused("digest")
    if type(limit) is not int or not 1 <= limit <= 32 * 1024**2:
        raise Refused("bound")
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | os.O_CLOEXEC)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 1 <= info.st_size <= limit:
            raise Refused("archive")
        ciphertext = stream.read(limit + 1)
    if not 1 <= len(ciphertext) <= limit or not hmac.compare_digest(
        hashlib.sha256(ciphertext).hexdigest(), digest
    ):
        raise Refused("seal")
    return ciphertext


def authenticate(ciphertext, age_command):
    """Check all sealed bytes before sending any plaintext to a restore."""
    proc = sp.run(age_command, input=ciphertext, stdout=sp.DEVNULL,
                  stderr=sp.DEVNULL, timeout=30)
    if proc.returncode != 0:
        raise Refused("authentication")


def restore(ciphertext, age_command, restore_command):
    """Use only the supplied bytes, require both children to succeed.

    A failed or interrupted restore invalidates the entire disposable target.
    No successful database action or production authorization is asserted here.
    """
    with sp.Popen(age_command, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL) as decrypt:
        try:
            with sp.Popen(restore_command, stdin=decrypt.stdout, stdout=sp.DEVNULL,
                          stderr=sp.DEVNULL) as db:
                try:
                    decrypt.stdout.close()
                    decrypt.communicate(input=ciphertext, timeout=30)
                    if decrypt.returncode != 0 or db.wait(timeout=30) != 0:
                        raise Refused("pipeline")
                finally:
                    if db.poll() is None:
                        db.kill()
        finally:
            if decrypt.poll() is None:
                decrypt.kill()
