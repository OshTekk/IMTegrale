"""Loopback-only rehearsal. No production config, launcher, systemd or Nginx."""
import hashlib
import multiprocessing as mp
from pathlib import Path
import re
import signal
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import unittest

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from ct105_return_bridge import Challenge, encode, open_verified
import test_ct105_return_order as order

HOST = "127.0.0.1"
SERVER = "source.invalid"
FRAME_LIMIT = 2048
BOUND = dict(window="fixture-window", identity="f"*64, boot="b"*64,
             profile="c"*64, units="d"*64)


def pin(conn, expected):
    der = conn.getpeercert(binary_form=True)
    return bool(der) and hashlib.sha256(der).digest() == expected


def signatory(root, ready, edge_pin):
    """Test endpoint, not a way to attest actual unit state."""
    root = Path(root)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.load_verify_locations(root / "ca.crt")
    ctx.load_cert_chain(root / "source.crt", root / "source.key")
    private = Ed25519PrivateKey.generate()
    with socket.socket() as listener:
        listener.bind((HOST, 0))
        listener.listen(3)
        listener.settimeout(4)
        ready.send((listener.getsockname()[1], private.public_key().public_bytes_raw()))
        for _ in range(3):
            try:
                conn, _ = listener.accept()
                with conn:
                    conn.settimeout(1)
                    with ctx.wrap_socket(conn, server_side=True) as tls:
                        if not pin(tls, edge_pin):
                            tls.sendall(b"NO\n")
                            continue
                        with tls.makefile("rb") as stream:
                            line = stream.readline(66)
                        if not re.fullmatch(rb"[a-f0-9]{64}\n", line):
                            tls.sendall(b"NO\n")
                            continue
                        receipt = encode(dict(BOUND, nonce=line[:-1].decode(),
                                              revision="0029", stage="source-ready"))
                        tls.sendall(private.sign(receipt).hex().encode() + b"\n" + receipt + b"\n")
            except (OSError, ValueError):
                continue


def fingerprint(path):
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(path.read_text())).digest()


def request(root, port, cert, nonce):
    ctx = ssl.create_default_context(cafile=str(root / "ca.crt"))
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    if cert:
        ctx.load_cert_chain(root / (cert + ".crt"), root / (cert + ".key"))
    with socket.create_connection((HOST, port), timeout=1) as conn:
        with ctx.wrap_socket(conn, server_hostname=SERVER) as tls:
            if not pin(tls, fingerprint(root / "source.crt")):
                raise ssl.SSLError("test source peer mismatch")
            tls.sendall(nonce.encode() + b"\n")
            with tls.makefile("rb") as stream:
                sig = stream.readline(130)
                if sig == b"NO\n":
                    return None
                if not re.fullmatch(rb"[a-f0-9]{128}\n", sig):
                    raise ssl.SSLError("no authenticated frame")
                raw = stream.readline(FRAME_LIMIT + 2)
                if not raw.endswith(b"\n") or len(raw) > FRAME_LIMIT + 1:
                    raise ssl.SSLError("bad receipt length")
                return raw[:-1], bytes.fromhex(sig.decode().strip())


def certificates(root):
    def openssl(*argv):
        subprocess.run(["openssl", *argv], cwd=root, stdin=subprocess.DEVNULL,
                       capture_output=True, check=True, timeout=5)

    openssl("req", "-new", "-x509", "-nodes", "-newkey", "ec",
            "-pkeyopt", "ec_paramgen_curve:prime256v1", "-days", "1",
            "-subj", "/CN=IMT rehearsal CA", "-keyout", "ca.key", "-out", "ca.crt")
    for name in ("source", "edge", "other"):
        # The second client even has the same subject. A trusted CA and an
        # identical subject do not establish that it is the authorized peer.
        subject = SERVER if name == "source" else "edge.invalid"
        (root / "extensions").write_text(
            "basicConstraints=CA:FALSE\n" +
            (f"extendedKeyUsage=serverAuth\nsubjectAltName=DNS:{SERVER}\n"
             if name == "source" else "extendedKeyUsage=clientAuth\n"))
        openssl("req", "-new", "-nodes", "-newkey", "ec",
                "-pkeyopt", "ec_paramgen_curve:prime256v1", "-subj", "/CN=" + subject,
                "-keyout", name + ".key", "-out", name + ".csr")
        openssl("x509", "-req", "-in", name + ".csr", "-CA", "ca.crt",
                "-CAkey", "ca.key", "-CAcreateserial", "-days", "1",
                "-extfile", "extensions", "-out", name + ".crt")


class TransportTest(unittest.TestCase):
    def test_return_after_operator_death_requires_the_designated_edge(self):
        with tempfile.TemporaryDirectory(prefix="imt-mtls-") as directory:
            root = Path(directory)
            certificates(root)
            ctx = mp.get_context("spawn")
            rx, tx = ctx.Pipe(duplex=False)
            proc = ctx.Process(target=signatory,
                               args=(str(root), tx, fingerprint(root / "edge.crt")))
            proc.start()
            tx.close()
            try:
                self.assertTrue(rx.poll(4), "signatory startup")
                port, raw_public = rx.recv()
                public = Ed25519PublicKey.from_public_bytes(raw_public)
                operator = subprocess.run(
                    [sys.executable, "-c", "import os,signal;os.kill(os.getpid(),signal.SIGKILL)"],
                    timeout=3, capture_output=True)
                self.assertEqual(operator.returncode, -signal.SIGKILL)
                self.assertTrue(proc.is_alive())
                self.assertIsNone(request(root, port, "other", "0"*64))
                with self.assertRaises((ssl.SSLError, ConnectionError)):
                    request(root, port, None, "0"*64)

                def verify(raw, sig):
                    try:
                        public.verify(sig, raw)
                    except InvalidSignature:
                        return False
                    return True

                lab, gate = order.ReturnTests().stack()
                start = time.monotonic()

                def clock():
                    return lab.now + (time.monotonic() - start)

                gate.clock = clock
                challenge = Challenge(clock=clock, verify_signature=verify, **BOUND)
                self.assertFalse(lab.open)
                raw, sig = request(root, port, "edge", challenge.nonce)
                open_verified(challenge, raw, sig, gate, lab.read_edge, lab.health,
                              lab.admit, lab.close, lab.check_front, lambda: not lab.open)
                self.assertTrue(lab.open)
                proc.join(3)
                self.assertEqual(proc.exitcode, 0)
            finally:
                rx.close()
                if proc.is_alive():
                    proc.kill()
                    proc.join(3)
                if not proc.is_alive():
                    proc.close()
