from __future__ import annotations

import base64
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread
from urllib.parse import parse_qs, urlsplit

import pytest
import requests
from app.config import get_settings
from app.crypto import EnvelopePurpose, RecipientPrivateKey, RecipientPrivateKeyring, parse_envelope
from app.database import SessionLocal
from app.main import app
from app.models import Account, DurableJob, Note, PassServiceSession, WebSession
from app.security import cookie_names, login_global_rate_limiter, login_rate_limiter
from app.services import imt_login_jobs, jobs, worker_runtime
from app.services.imt import PASS_LOGIN_URL, PASS_REPORT_URL, ImtPassClient
from app.services.jobs import claim_job, enqueue_job, process_one, purge_expired_imt_login_jobs
from app.services.login_rate_limits import _rate_key
from app.services.pass_gateway import complete_pass_operation, reserve_pass_operation
from app.services.sync_worker_credentials import (
    PurposeCredentials,
    SyncWorkerCredentials,
    build_sync_runtime_context,
)
from fastapi.testclient import TestClient
from sqlalchemy import func, select

LOGIN = "/api/v1/auth/login/imt"
RESULT = f"{LOGIN}/result"
USERNAME = "synthetic.student@example.test"
PASSWORD = "synthetic-password"
CAS_FORM = '<form><input name="username"><input type="password" name="password"></form>'


def _purpose(seed: int) -> PurposeCredentials:
    key = RecipientPrivateKey.from_raw_bytes(bytes([seed]) * 32)
    return PurposeCredentials(
        key.public_key,
        RecipientPrivateKeyring([(key.key_id, key)], active_key_id=key.key_id),
    )


@pytest.fixture
def runtime(monkeypatch):
    login = _purpose(17)
    monkeypatch.setitem(app.state._state, "imt_login_public_key", login.public_key)
    for kind in ("imt", "imt-password"):
        login_rate_limiter.reset(_rate_key(f"peer:testclient|{kind}"))
    login_global_rate_limiter.reset("all-logins")
    return build_sync_runtime_context(SyncWorkerCredentials(_purpose(18), _purpose(19), login))


@pytest.fixture
def portal(monkeypatch):
    history = []

    class Portal(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def serve(self):
            host = self.headers["Host"]
            path = urlsplit(self.path).path
            history.append((self.command, host, path))
            status, body, mime = 200, "", "text/html"
            headers = {}
            if host.startswith("cas.") and self.command == "POST":
                credentials = parse_qs(self.rfile.read(int(self.headers["Content-Length"])).decode())
                assert credentials == {"username": [USERNAME], "password": [PASSWORD]}
                status = 302
                headers["Location"] = (
                    "https://hub.imt-atlantique.fr/comp2/signed-in"
                    if path == "/cas/hub" else "https://pass.imt-atlantique.fr/OpDotNet/welcome"
                )
            elif host.startswith("cas."):
                body = CAS_FORM
            elif path == urlsplit(PASS_LOGIN_URL).path:
                body = '<a href="https://cas.imt-atlantique.fr/cas/login">CAS</a>'
            elif path == "/OpDotNet/welcome":
                body = "<p>PASS</p>"
                headers["Set-Cookie"] = "synthetic-pass=opaque; Path=/; Secure; HttpOnly"
            elif path == urlsplit(PASS_REPORT_URL).path:
                body = '{"ExportUrlBase":"/OpDotNet/synthetic-export?sample=1"}'
            elif path == "/OpDotNet/synthetic-export":
                body = (
                    "<table><tr><td>Evaluation ABC123</td></tr>"
                    "<tr><td>Examen</td><td>Classique /20</td><td>1</td><td>16</td></tr></table>"
                )
            elif path == "/comp2/":
                status = 302
                headers["Location"] = "https://cas.imt-atlantique.fr/cas/hub"
            elif path == "/comp2/signed-in":
                headers["Set-Cookie"] = "synthetic-hub=opaque; Path=/; Secure; HttpOnly"
            elif "/back/" in path:
                mime = "application/json"
                if path.endswith("/login"):
                    body = '{"token":"synthetic-hub-token-001"}'
                elif path.endswith("/user"):
                    body = '{"etudiant":{"etudiant_id":1}}'
                else:
                    body = '{"data":[]}'
            self.send_response(status)
            self.send_header("Content-Type", mime)
            for name, value in headers.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body.encode())

        do_GET = do_POST = serve

    server = ThreadingHTTPServer(("127.0.0.1", 0), Portal)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()

    class LocalPortalAdapter(requests.adapters.HTTPAdapter):
        def send(self, request, **kwargs):
            parsed = urlsplit(request.url)
            assert parsed.hostname in {
                "cas.imt-atlantique.fr", "pass.imt-atlantique.fr", "hub.imt-atlantique.fr"
            }
            local = request.copy()
            local.url = f"http://127.0.0.1:{server.server_port}{parsed.path}?{parsed.query}"
            local.headers["Host"] = parsed.netloc
            kwargs["proxies"] = {}
            response = super().send(local, **kwargs)
            response.url = request.url
            response.request = request
            return response

    original_init = ImtPassClient.__init__

    def init(client, *args, **kwargs):
        original_init(client, *args, **kwargs)
        client.session.mount("https://", LocalPortalAdapter())

    monkeypatch.setattr(ImtPassClient, "__init__", init)
    try:
        yield history
    finally:
        server.shutdown()
        thread.join(timeout=5)
        server.server_close()


def _browser():
    return TestClient(app, base_url="https://postgres.test")


def _submit(browser):
    response = browser.post(LOGIN, json={"username": USERNAME, "password": PASSWORD})
    assert response.status_code == 202, response.text
    assert response.headers["cache-control"] == "no-store"
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "Secure" in response.headers["set-cookie"]
    assert response.json()["expires_in"] == 300
    session, csrf = cookie_names(get_settings())
    assert browser.cookies.get(session) is None and browser.cookies.get(csrf) is None
    return response.json()["ticket"]


def test_synthetic_portal_and_parallel_one_time_browser_redemption(runtime, portal):
    with _browser() as browser, _browser() as outsider:
        ticket = _submit(browser)
        assert not portal
        with SessionLocal() as db:
            job = db.scalar(select(DurableJob))
            assert job is not None and job.status == "queued"
            assert job.idempotency_key == hashlib.sha256(ticket.encode()).hexdigest()
            assert PASSWORD not in json.dumps(job.payload) and USERNAME not in json.dumps(job.payload)
            envelope = parse_envelope(base64.b64decode(job.payload["envelope"]))
            assert envelope.purpose is EnvelopePurpose.IMT_LOGIN_REQUEST
            assert db.scalar(select(func.count()).select_from(WebSession)) == 0
        assert outsider.post(RESULT, json={"ticket": ticket}).status_code == 404
        assert browser.post(RESULT, json={"ticket": ticket}).json() == {"status": "pending"}
        assert process_one("imt_login", sync_runtime=runtime)
        assert ("POST", "cas.imt-atlantique.fr", "/cas/login") in portal
        assert ("POST", "cas.imt-atlantique.fr", "/cas/hub") in portal
        assert ("GET", "hub.imt-atlantique.fr", "/comp2/back/api/resultat_ue/1") in portal
        assert get_settings().academic_archive_dir is None
        with SessionLocal() as db:
            assert db.scalar(select(Note.raw_score)) == 16
            assert db.scalar(select(func.count()).select_from(PassServiceSession)) == 1
            assert db.scalar(select(func.count()).select_from(WebSession)) == 0
            assert "envelope" not in db.scalar(select(DurableJob)).payload
        assert outsider.post(RESULT, json={"ticket": ticket}).status_code == 404

        binding = dict(browser.cookies)
        with ThreadPoolExecutor(max_workers=2) as executor:
            def redeem(_):
                with _browser() as worker_browser:
                    worker_browser.cookies.update(binding)
                    return worker_browser.post(RESULT, json={"ticket": ticket})

            successful, rejected = sorted(executor.map(redeem, range(2)), key=lambda r: r.status_code)
        assert [successful.status_code, rejected.status_code] == [200, 404]
        assert successful.json()["authenticated"] is True
        session, csrf = cookie_names(get_settings())
        assert successful.cookies.get(session) and successful.cookies.get(csrf)
        browser.cookies.update(successful.cookies)
        assert browser.get("/api/v1/auth/session").json()["authenticated"] is True
        logout = browser.post("/api/v1/auth/logout", headers={"X-CSRF-Token": browser.cookies.get(csrf)})
        assert logout.status_code == 200


def test_expiry_prevents_worker_io_and_removes_envelope(runtime, portal, monkeypatch):
    with _browser() as browser:
        ticket = _submit(browser)
        with SessionLocal() as db:
            expires_at = db.scalar(select(DurableJob)).payload["expires_at"]
        boundary = datetime.fromtimestamp(expires_at, UTC)
        monkeypatch.setattr(imt_login_jobs, "utcnow", lambda: boundary)
        assert process_one("imt_login", sync_runtime=runtime)
        assert not portal
        with SessionLocal() as db:
            job = db.scalar(select(DurableJob))
            assert job.error_code == "IMT_LOGIN_EXPIRED"
            assert "envelope" not in job.payload
        monkeypatch.setattr("app.routers.auth.utcnow", lambda: boundary)
        assert browser.post(RESULT, json={"ticket": ticket}).status_code == 410
        purge_expired_imt_login_jobs(now=boundary)
        with SessionLocal() as db:
            assert db.scalar(select(func.count()).select_from(DurableJob)) == 0
            assert db.scalar(select(func.count()).select_from(Account)) == 0


@pytest.mark.parametrize("portal_busy", [False, True], ids=["worker-busy", "portal-busy"])
def test_a_blocked_sync_handler_does_not_delay_a_login_job(runtime, portal, monkeypatch, portal_busy):
    sync_blocked = Event()
    release_sync = Event()
    stop = Event()

    def block_sync(_claim, _runtime):
        lease = None
        if portal_busy:
            lease = reserve_pass_operation(
                account_id=None, target_ref="synthetic-sync", kind="manual", actor="owner"
            )
        try:
            sync_blocked.set()
            assert release_sync.wait(10)
        finally:
            if lease is not None:
                complete_pass_operation(
                    lease, success=True, request_count=0, session_reused=False,
                    full_sso_performed=False, profile_fetched=False,
                )

    monkeypatch.setattr(jobs, "_process_sync_job", block_sync)
    with SessionLocal() as db:
        enqueue_job(db, kind="sync", idempotency_key="synthetic-sync", account_id=None, payload={})
        db.commit()

    with ThreadPoolExecutor(max_workers=1) as executor, _browser() as browser:
        worker = executor.submit(
            worker_runtime._run_worker,
            "sync",
            stop=stop,
            runtime_details=worker_runtime.ISOLATED_SYNC_RUNTIME_DETAILS,
            sync_runtime=runtime,
        )
        try:
            assert sync_blocked.wait(5)
            ticket = _submit(browser)
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                response = browser.post(RESULT, json={"ticket": ticket})
                if response.json().get("status") != "pending":
                    break
                time.sleep(0.05)
            if portal_busy:
                assert response.status_code == 409
                assert response.json()["detail"]["code"] == "PASS_BUSY"
                assert int(response.headers["retry-after"]) > 0
                assert not portal
            else:
                assert response.json().get("authenticated") is True
                assert ("POST", "cas.imt-atlantique.fr", "/cas/login") in portal
        finally:
            stop.set()
            release_sync.set()
        worker.result(timeout=5)


@pytest.mark.parametrize("failure", ["missing-key", "worker-error", "worker-crash"])
def test_worker_failures_never_issue_session(runtime, portal, monkeypatch, failure):
    with _browser() as browser:
        ticket = _submit(browser)
        if failure == "missing-key":
            assert process_one("imt_login", sync_runtime=replace(runtime, imt_login_keyring=None))
            expected = "IMT_LOGIN_KEY_UNAVAILABLE"
        elif failure == "worker-crash":
            assert claim_job("imt_login") is not None
            assert browser.post(RESULT, json={"ticket": ticket}).json() == {"status": "pending"}
            with SessionLocal() as db:
                end = db.scalar(select(DurableJob)).payload["expires_at"]
            purge_expired_imt_login_jobs(now=datetime.fromtimestamp(end, UTC))
            assert browser.post(RESULT, json={"ticket": ticket}).status_code == 404
            expected = None
        else:
            def fail(**_kwargs):
                raise RuntimeError(PASSWORD)

            monkeypatch.setattr(imt_login_jobs, "perform_login_operation", fail)
            assert process_one("imt_login", sync_runtime=runtime)
            expected = "IMT_LOGIN_WORKER_FAILED"
        if expected:
            response = browser.post(RESULT, json={"ticket": ticket})
            assert response.status_code == 503
            assert response.json()["detail"]["code"] == expected
            assert PASSWORD not in response.text
            assert "set-cookie" not in response.headers
        assert not portal
        with SessionLocal() as db:
            assert db.scalar(select(func.count()).select_from(WebSession)) == 0
            assert db.scalar(select(func.count()).select_from(DurableJob)) == 0
