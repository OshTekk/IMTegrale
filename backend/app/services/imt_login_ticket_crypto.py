from __future__ import annotations

import base64
import json
import os
from pathlib import Path

from app.crypto import (
    EnvelopePurpose,
    HpkeEnvelopeError,
    PlaintextProfile,
    RecipientPrivateKeyring,
    RecipientPublicKey,
    open_envelope,
    seal_envelope,
)
from app.crypto.errors import EnvelopeFormatError
from app.crypto.hpke_context import IMT_LOGIN_REQUEST_FRAME_SIZE, ImtLoginRequestContext
from app.services.systemd_public_credentials import PublicCredentialUnavailable, read_public_credential

LOGIN_PRIVATE = "imt-login-request-private"
LOGIN_PUBLIC = "imt-login-request-public"
PURPOSE = EnvelopePurpose.IMT_LOGIN_REQUEST
PROFILE = PlaintextProfile.IMT_LOGIN_REQUEST_V1


def load_login_public_key() -> RecipientPublicKey | None:
    directory = os.environ.get("IMT_LOGIN_PUBLIC_CREDENTIALS_DIRECTORY")
    if not directory:
        return None
    try:
        raw = read_public_credential(
            Path(directory), credential_name=LOGIN_PUBLIC, expected_names={LOGIN_PUBLIC}
        )
        return RecipientPublicKey.from_raw_bytes(raw)
    except (PublicCredentialUnavailable, HpkeEnvelopeError):
        return None


def seal_login_request(
    key: RecipientPublicKey, digest: str, expires_at: int, data: dict
) -> str:
    encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    if len(encoded) > IMT_LOGIN_REQUEST_FRAME_SIZE:
        raise EnvelopeFormatError
    envelope = seal_envelope(
        key,
        purpose=PURPOSE,
        profile=PROFILE,
        context=ImtLoginRequestContext(bytes.fromhex(digest), expires_at),
        plaintext=encoded.ljust(IMT_LOGIN_REQUEST_FRAME_SIZE, b"\0"),
    )
    return base64.b64encode(envelope.to_bytes()).decode("ascii")


def open_login_request(
    keyring: RecipientPrivateKeyring, digest: str, expires_at: int, envelope: str
) -> dict:
    frame = open_envelope(
        base64.b64decode(envelope, validate=True),
        keyring,
        purpose=PURPOSE,
        profile=PROFILE,
        context=ImtLoginRequestContext(bytes.fromhex(digest), expires_at),
    )
    return json.loads(frame.rstrip(b"\0"))
