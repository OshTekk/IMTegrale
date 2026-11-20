from __future__ import annotations

from dataclasses import replace

from app.crypto import RecipientPrivateKey, RecipientPrivateKeyring
from app.services.imt_login_jobs import _read_internal_result
from app.services.jobs import process_one
from app.services.sync_worker_credentials import (
    PurposeCredentials,
    SyncWorkerCredentials,
    build_sync_runtime_context,
)
from fastapi.testclient import TestClient

LOGIN = "/api/v1/auth/login/imt"


def _purpose(seed: int) -> PurposeCredentials:
    key = RecipientPrivateKey.from_raw_bytes(bytes([seed]) * 32)
    return PurposeCredentials(
        key.public_key, RecipientPrivateKeyring([(key.key_id, key)], active_key_id=key.key_id)
    )


LOGIN_PURPOSE = _purpose(71)
TEST_RUNTIME = build_sync_runtime_context(
    SyncWorkerCredentials(_purpose(72), _purpose(0x42), LOGIN_PURPOSE)
)


def complete_login(client, submission):
    if submission.status_code != 202:
        return submission
    runtime = replace(
        TEST_RUNTIME, pass_session_sealer=getattr(client.app.state, "pass_session_sealer", None)
    )
    process_one("imt_login", sync_runtime=runtime)
    return client.post(f"{LOGIN}/result", json={"ticket": submission.json()["ticket"]})


def process_internal_result(job_id):
    process_one("imt_login", sync_runtime=TEST_RUNTIME)
    return _read_internal_result(job_id)


class ImtJourneyClient(TestClient):
    """Perform the full login journey when seeding an authenticated test."""

    def post(self, url, *args, **kwargs):
        response = super().post(url, *args, **kwargs)
        if url == LOGIN:
            return complete_login(self, response)
        return response
