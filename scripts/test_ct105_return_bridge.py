"""Ed25519 genuine verification with synthetic keys; no socket or actuator."""
import json
import signal
import subprocess as sp
import sys
import unittest

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from ct105_return_bridge import Challenge, encode, open_verified
from ct105_return_order import Refusal
import test_ct105_return_order as order


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.src = Ed25519PrivateKey.generate()
        self.unknown = Ed25519PrivateKey.generate()
        self.now = 12.0

    def challenge(self, **kw):
        def verify(raw, sig):
            try:
                self.src.public_key().verify(sig, raw)
                return True
            except InvalidSignature:
                return False
        return Challenge(window="fixture-window", identity="f"*64, boot="b"*64,
                         profile="c"*64, units="d"*64, clock=lambda:self.now,
                         verify_signature=kw.get("verify",verify))

    def envelope(self, c, **changes):
        return {"nonce":c.nonce,"window":"fixture-window","identity":"f"*64,"boot":"b"*64,
                "profile":"c"*64,"units":"d"*64,"revision":"0029","stage":"source-ready"} | changes

    def test_only_exact_signature_can_open_through_existing_gate(self):
        c=self.challenge()
        payload=encode(self.envelope(c))
        lab,gate=order.ReturnTests().stack()
        # The existing gate independently checks edge bytes, fresh health and
        # scheduled timers, and has its own post-open closure behavior.
        open_verified(c,payload,self.src.sign(payload),gate,lab.read_edge,lab.health,
                      lab.admit,lab.close,lab.check_front,lambda:not lab.open)
        self.assertTrue(lab.open)
        with self.assertRaisesRegex(Refusal,"CHALLENGE_USED"):
            c.translate(payload,self.src.sign(payload))

    def test_cross_window_nonce_boot_units_revision_rejected_even_when_signed(self):
        for changes in (dict(window="other"),dict(nonce="a"*64),dict(boot="a"*64),
                        dict(units="a"*64),dict(revision="0033"),dict(stage="healthy")):
            with self.subTest(changes=changes):
                c=self.challenge()
                payload=encode(self.envelope(c,**changes))
                with self.assertRaisesRegex(Refusal,"BINDING"):
                    c.translate(payload,self.src.sign(payload))

    def test_wrong_key_or_noncanonical_payload_consumes_challenge(self):
        c=self.challenge()
        payload=encode(self.envelope(c))
        with self.assertRaisesRegex(Refusal,"SIGNATURE"):
            c.translate(payload,self.unknown.sign(payload))
        with self.assertRaisesRegex(Refusal,"CHALLENGE_USED"):
            c.translate(payload,self.src.sign(payload))
        c=self.challenge()
        raw=json.dumps(self.envelope(c)).encode()
        with self.assertRaisesRegex(Refusal,"BINDING"):
            c.translate(raw,self.src.sign(raw))

    def test_delay_and_replay_from_different_challenge(self):
        c=self.challenge()
        payload=encode(self.envelope(c))
        sig=self.src.sign(payload)
        with self.assertRaisesRegex(Refusal,"BINDING"):
            self.challenge().translate(payload,sig)
        self.now=16.0
        with self.assertRaisesRegex(Refusal,"EXPIRED"):
            c.translate(payload,sig)


    def test_operator_death_does_not_make_edge_accept_unbound_proof(self):
        # The child represents only the operator; it has no signing key.
        operator = sp.run([sys.executable, "-B", "-c",
                           "import os,signal;os.kill(os.getpid(),signal.SIGKILL)"],
                          capture_output=True, timeout=3)
        self.assertEqual(operator.returncode, -signal.SIGKILL)
        # The independent fixture source stays alive. A newly issued challenge
        # translates to the time of issuance even if signing occurs later.
        c = self.challenge()
        payload = encode(self.envelope(c))
        self.now = 14.0
        self.assertEqual(c.translate(payload, self.src.sign(payload)).local_tick, 12.0)

    def test_bad_proof_never_calls_gate(self):
        lab,gate=order.ReturnTests().stack()
        c=self.challenge()
        payload=encode(self.envelope(c))
        with self.assertRaisesRegex(Refusal,"SIGNATURE"):
            open_verified(c,payload,self.unknown.sign(payload),gate,lab.read_edge,lab.health,
                          lab.admit,lab.close,lab.check_front,lambda:not lab.open)
        self.assertEqual(lab.actions,[])

    def test_expiry_during_health_refuses_before_actuation(self):
        lab,gate=order.ReturnTests().stack()
        c=self.challenge()
        payload=encode(self.envelope(c))

        def health():
            self.now = 16.0
            return lab.health()

        with self.assertRaisesRegex(Refusal,"BRIDGE_EXPIRED"):
            open_verified(c,payload,self.src.sign(payload),gate,lab.read_edge,health,
                          lab.admit,lab.close,lab.check_front,lambda:not lab.open)
        self.assertNotIn(("edge","open"),lab.actions)


    def test_expiry_during_postcheck_recloses_front(self):
        lab, gate = order.ReturnTests().stack()
        c = self.challenge()
        payload = encode(self.envelope(c))

        def postcheck():
            self.assertTrue(lab.open)
            self.now = 16.0
            return True

        with self.assertRaisesRegex(Refusal, "BRIDGE_EXPIRED"):
            open_verified(c, payload, self.src.sign(payload), gate, lab.read_edge,
                          lab.health, lab.admit, lab.close, postcheck, lambda: not lab.open)
        self.assertFalse(lab.open)
        self.assertEqual(lab.actions[-2:], [("edge", "open"), ("edge", "close")])
