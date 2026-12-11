"""Private local evidence journal. No production transport, leases or actuators."""

import hashlib
import json
import os
import stat

from ct105_dump_gate import digest


class Refused(RuntimeError):
    pass


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
            + "\n").encode("ascii")


class Journal:
    """One-use private journal; a sealed archive is not an accepted restore.

    Exclusive same-UID adapter and trusted parent directory are preconditions.
    The append-only format is not authentication against someone who can write
    the journal directory. Caller must bind window, receipt and archive.
    """

    def __init__(self, path, binding):
        if not digest(binding):
            raise Refused("BINDING")
        self.binding = binding
        self._claim_pid = None
        self.fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        info = os.fstat(self.fd)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            self.close()
            raise Refused("DIRECTORY")

    def __enter__(self):
        return self

    def close(self):
        os.close(self.fd)

    def __exit__(self, *exc):
        self.close()

    def _read(self, name):
        try:
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                         dir_fd=self.fd)
        except FileNotFoundError:
            return None
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1
                or not 1 <= info.st_size <= 1024):
                raise Refused("RECORD")
            raw = stream.read(1025)
        try:
            value = json.loads(raw)
            if raw != encode(value):
                raise Refused("CANONICAL")
        except (ValueError, TypeError, RecursionError):
            raise Refused("RECORD") from None
        return value

    def _write(self, name, value):
        raw = encode(value)
        try:
            fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                         0o600, dir_fd=self.fd)
        except FileExistsError:
            raise Refused("ALREADY_USED") from None
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.fsync(self.fd)
        if self._read(name) != value:
            raise Refused("READBACK")

    def _digest(self, value):
        return hashlib.sha256(encode(value)).hexdigest()

    def claim(self):
        # Never reuse a directory that already contains any terminal record.
        if self._read("accepted.json") is not None:
            raise Refused("ALREADY_USED")
        self._write("claimed.json", {"binding": self.binding})
        self._claim_pid = os.getpid()

    def accept(self, archive, receipt):
        if not digest(archive) or not digest(receipt):
            raise Refused("DIGEST")
        claim = self._read("claimed.json")
        if claim != {"binding": self.binding}:
            raise Refused("CLAIM")
        if self._claim_pid != os.getpid():
            raise Refused("CLAIM_OWNER")
        self._write("accepted.json", {"binding": self.binding, "claim": self._digest(claim),
                                      "archive": archive, "receipt": receipt})

    def status(self):
        claim = self._read("claimed.json")
        final = self._read("accepted.json")
        if claim is None and final is None:
            return "NOT_STARTED"
        if claim != {"binding": self.binding}:
            raise Refused("CLAIM")
        if final is None:
            return "INCOMPLETE_NO_PROMOTION"
        if (type(final) is not dict or set(final) != {"binding", "claim", "archive", "receipt"}
            or final["binding"] != self.binding or final["claim"] != self._digest(claim)
            or not digest(final["archive"]) or not digest(final["receipt"])):
            raise Refused("ACCEPTED_RECORD")
        return "ARCHIVE_ACCEPTED_RESTORE_STILL_REQUIRED"
