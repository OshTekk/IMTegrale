"""Non-actuating source-to-edge proof bridge for the A–D rehearsal.

The edge owns the expected profile, public-key verifier, and local clock.
Track nonce and expiry locally, never compare two machines' monotonic clocks.
"""

import json
import math
import secrets

from ct105_return_order import Receipt, Refusal, require, sha


FIELDS = frozenset({"nonce", "window", "identity", "boot", "profile",
                    "units", "revision", "stage"})


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def pairs(items):
    result = {}
    for key, value in items:
        require(key not in result, "BRIDGE_DUPLICATE")
        result[key] = value
    return result


class Challenge:
    """Verify a source envelope once. The existing Gate still controls admission.

    verify_signature takes bytes and signature, and succeeds only by literal True.
    The signing source must itself independently verify readiness/state and
    ownership of the specific maintenance scope, not sign caller-provided states.
    """

    def __init__(self, *, window, identity, boot, profile, units, clock, verify_signature):
        require(type(window) is str and bool(window) and len(window) <= 128 and window.isascii()
                and all(sha(x) for x in (identity, boot, profile, units)), "BRIDGE_BINDING")
        self._clock = clock
        self._verify = verify_signature
        self._issued = self._now()
        self._expected = {
            "nonce": secrets.token_hex(32), "window": window, "identity": identity,
            "boot": boot, "profile": profile, "units": units, "revision": "0029",
            "stage": "source-ready",
        }
        self._used = False

    @property
    def nonce(self):
        return self._expected["nonce"]

    def _now(self):
        now = self._clock()
        require(type(now) is float and math.isfinite(now), "BRIDGE_CLOCK")
        return now

    def _fresh(self):
        now = self._now()
        require(0 <= now - self._issued <= 3.0, "BRIDGE_EXPIRED")
        return now

    def translate(self, raw, signature):
        require(not self._used, "BRIDGE_CHALLENGE_USED")
        self._used = True
        self._fresh()
        require(type(raw) is bytes and 0 < len(raw) <= 2048 and
                type(signature) is bytes and len(signature) == 64, "BRIDGE_FRAME")
        require(self._verify(raw, signature) is True, "BRIDGE_SIGNATURE")
        try:
            value = json.loads(raw.decode("ascii"), object_pairs_hook=pairs)
            require(type(value) is dict and value.keys() == FIELDS and
                    value == self._expected and raw == encode(value), "BRIDGE_BINDING")
        except (ValueError, TypeError, RecursionError):
            raise Refusal("BRIDGE_FRAME") from None
        self._fresh()
        # Anchor the translated receipt to the local challenge ISSUE, not receipt
        # arrival. It cannot reset the existing Gate's allowance for freshness.
        return Receipt(value["window"], value["identity"], "source-ready", self._issued)


def open_verified(challenge, raw, signature, gate, read_edge, health, admit,
                  close, check_front, check_closed):
    """Single supported bridge call; verification never actuates by itself."""
    proof = challenge.translate(raw, signature)

    def fresh_admit():
        challenge._fresh()
        admit()

    return gate.open_front(proof, read_edge, health, fresh_admit, close, check_front, check_closed,
                           confirm_proof=challenge._fresh)
