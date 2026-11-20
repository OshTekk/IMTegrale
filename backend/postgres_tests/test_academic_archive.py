from __future__ import annotations

import json
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event

import pytest
import requests
from app import cli
from app.config import get_settings
from app.crypto import RecipientPrivateKey, RecipientPrivateKeyring
from app.database import SessionLocal, engine, utcnow
from app.main import app
from app.models import Account, LeaderboardProfile, SyncRequest
from app.services import academic_archive, imt, worker_runtime
from app.services.jobs import process_one
from app.services.leaderboard import LEADERBOARD_CONSENT_VERSION, join_leaderboard
from app.services.sync_control import reserve_sync_request
from app.services.sync_worker_credentials import (
    PurposeCredentials,
    SyncWorkerCredentials,
    build_sync_runtime_context,
)
from sqlalchemy import text
from tests.imt_test_client import ImtJourneyClient

FIXTURES = Path(__file__).parent / "fixtures" / "academic_replay"
BEARER = "fictional-bearer-sso-1234567890"
COOKIE = "fictional-pass-cookie-1234567890"
REPORT = (
    "https://pass.imt-atlantique.fr/OpDotNet/export?ticket=fictional-url-ticket"
    "&Format=HTML4.0&rc%3ASection=0&rc%3AToolbar=false"
)
RESULTS = f"{imt.COMPETENCIES_RESULTS_BASE_URL}/101"


def _response(url, body=b"", *, media_type="text/html"):
    response = requests.Response()
    response.url = url
    response.status_code = 200
    response.headers["Content-Type"] = media_type
    response.headers["Set-Cookie"] = f"synthetic_cookie={COOKIE}; Path=/; Secure"
    response.encoding = "utf-8"
    response._content = body
    return response


@pytest.fixture
def capture(tmp_path, monkeypatch):
    if not shutil.which("age") or not shutil.which("age-keygen"):
        pytest.skip("Qualification de la capture avec age natif")
    identity = tmp_path / "identity"
    subprocess.run(["age-keygen", "-o", str(identity)], check=True, capture_output=True)
    recipient = subprocess.check_output(["age-keygen", "-y", str(identity)], text=True).strip()
    directory = tmp_path / "captures"
    directory.mkdir(mode=0o700)
    settings = get_settings()
    monkeypatch.setitem(settings.__dict__, "academic_archive_dir", directory)
    monkeypatch.setitem(settings.__dict__, "academic_archive_recipient", recipient)
    monkeypatch.setattr(settings, "pass_quiet_period_seconds", 0)
    monkeypatch.setattr(settings, "pass_hourly_quota", 12)
    payload = json.loads((FIXTURES / "hub.json").read_text())["ues"]
    responses = {
        imt.CAS_LOGIN_URL: _response(imt.CAS_LOGIN_URL, b'<form><input type="password"></form>'),
        imt.PASS_REPORT_URL: _response(
            imt.PASS_REPORT_URL,
            b'{"ExportUrlBase":"/OpDotNet/export?ticket=fictional-url-ticket"}',
        ),
        REPORT: _response(REPORT, (FIXTURES / "pass.html").read_bytes()),
        imt.PASS_PROFILE_URL: _response(imt.PASS_PROFILE_URL),
        imt.COMPETENCIES_HOME_URL: _response(imt.COMPETENCIES_HOME_URL, b"fictional-hub-sso-page"),
        imt.COMPETENCIES_CSRF_URL: _response(imt.COMPETENCIES_CSRF_URL, b"fictional-csrf-body"),
        imt.COMPETENCIES_USER_URL: _response(
            imt.COMPETENCIES_USER_URL, b'{"etudiant":{"etudiant_id":101}}', media_type="application/json",
        ),
        RESULTS: _response(RESULTS, json.dumps(payload).encode(), media_type="application/json"),
    }

    def forbidden(*_args, **_kwargs):
        pytest.fail("Aucun réseau pour les échanges portails synthétiques")

    def authenticate(client, *_args):
        client._get(imt.CAS_LOGIN_URL)
        client.session.cookies.set("ASP.NET_SessionId", COOKIE, domain="pass.imt-atlantique.fr", path="/")
        client.authenticated = True

    def post(_client, url, **_kwargs):
        if url == imt.COMPETENCIES_LOGIN_URL:
            return _response(url, json.dumps({"token": BEARER}).encode(), media_type="application/json")
        assert url == imt.COMPETENCIES_LOGOUT_URL
        return _response(url, b"fictional-logout-body")

    monkeypatch.setattr(requests.Session, "request", forbidden)
    monkeypatch.setattr(imt.ImtPassClient, "authenticate", authenticate)
    monkeypatch.setattr(imt.ImtPassClient, "_get", lambda self, url, **_kw: responses[url])
    monkeypatch.setattr(imt.ImtPassClient, "_post", post)
    monkeypatch.setattr(imt.ImtPassClient, "_complete_hub_sso", lambda _self, response, _creds: response)
    yield directory, identity, responses
    identity.unlink(missing_ok=True)


@pytest.fixture
def archive_web_client(request):
    peer = f"synthetic-archive-{request.node.name}"
    with ImtJourneyClient(app, base_url="https://postgres.test", client=(peer, 50000)) as client:
        yield client


def _login(client):
    return client.post("/api/v1/auth/login/imt", json={
        "username": "capture@imt-atlantique.fr", "password": "fictional-input-password",
    })


def _counts():
    with SessionLocal() as db:
        return tuple(db.scalar(text(f"SELECT count(*) FROM {table}")) for table in (
            "notes", "academic_imports", "academic_changes", "leaderboard_profiles", "notification_outbox",
        ))


def test_only_admissible_payloads_are_captured_before_domain_parsing(
    capture, monkeypatch, archive_web_client,
):
    directory, identity, responses = capture
    pass_parser = imt.parse_pass_export
    hub_parser = imt.parse_competency_api_payload

    def pass_parse(content):
        assert len(list(directory.glob("*.age"))) == 1
        return pass_parser(content)

    def hub_parse(payload, **kw):
        assert len(list(directory.glob("*.age"))) == 2
        return hub_parser(payload, **kw)

    monkeypatch.setattr(imt, "parse_pass_export", pass_parse)
    monkeypatch.setattr(imt, "parse_competency_api_payload", hub_parse)
    assert _login(archive_web_client).status_code == 200
    captures = sorted(directory.glob("*.age"))
    assert len(captures) == 2
    for file in captures:
        assert file.stat().st_mode & 0o777 == 0o600
        assert file.read_bytes().startswith(b"age-encryption.org/v1\n")
        clear = subprocess.check_output(["age", "-d", "-i", str(identity), str(file)])
        metadata, body = clear.split(b"\n", 1)
        provenance = json.loads(metadata)
        assert provenance["parser_version"] == "1"
        assert body == responses[REPORT if provenance["source"] == "pass" else RESULTS].content
        for forbidden in (
            BEARER, COOKIE, "fictional-csrf-body", "fictional-url-ticket", "fictional-input-password",
            "fictional-hub-sso-page", "fictional-logout-body", "Set-Cookie", "Authorization", "etudiant_id",
        ):
            assert forbidden.encode() not in clear


@pytest.mark.parametrize("failure", [
    "storage-pass", "storage-hub", "pass-sso", "pass-redirect", "pass-secret", "hub-secret", "hub-echo",
    "short-cookie",
])
def test_failed_capture_does_not_publish(capture, monkeypatch, failure, archive_web_client):
    directory, _identity, responses = capture
    if failure == "storage-pass":
        monkeypatch.setitem(get_settings().__dict__, "academic_archive_dir", directory / "absent")
    elif failure == "storage-hub":
        original = imt.ImtPassClient._get

        def get(self, url, **options):
            if url == RESULTS:
                monkeypatch.setitem(get_settings().__dict__, "academic_archive_dir", directory / "absent")
            return original(self, url, **options)

        monkeypatch.setattr(imt.ImtPassClient, "_get", get)
    elif failure == "pass-sso":
        responses[REPORT]._content += b'<form><input type="password" name="password"></form>'
    elif failure == "pass-redirect":
        responses[REPORT].url = imt.PASS_LOGIN_URL
    elif failure == "pass-secret":
        responses[REPORT]._content += f"<p>{COOKIE}</p>".encode()
    elif failure == "short-cookie":
        responses[REPORT].headers["Set-Cookie"] = "session=zQ7; Path=/; Secure"
        responses[REPORT]._content += b"<p>zQ7</p>"
    else:
        payload = responses[RESULTS].json()
        payload["data"][0]["token" if failure == "hub-secret" else "nom"] = BEARER
        responses[RESULTS]._content = json.dumps(payload).encode()

    before = _counts()
    assert _login(archive_web_client).status_code == 503
    assert _counts() == before
    assert len(list(directory.glob("*.age"))) == int(failure in {"storage-hub", "hub-secret", "hub-echo"})


def test_encrypted_replay_is_authorized_and_idempotent(capture, monkeypatch, capsys, tmp_path):
    if engine.url.host is not None or not engine.url.query.get("host", "").startswith("/"):
        pytest.skip("Rejeu autorisé sur PostgreSQL isolé, socket Unix privé")
    directory, identity, _ = capture
    monkeypatch.setattr(cli, "configure_json_logging", lambda **_kwargs: None)
    portal = imt.ImtPassClient()
    portal.fetch_entries_authenticated(include_competencies=True)
    captures = {file.name.split("-")[-1]: file for file in directory.glob("*.age")}
    assert captures.keys() == {"pass.age", "hub.age"}
    with SessionLocal.begin() as db:
        account = Account(
            imt_username="replay-archive@example.test", display_name="Fictif", campus="rennes",
            program="FIP", promotion_year=2028,
        )
        db.add(account)
        db.flush()
        account_id = account.id
        consent = datetime(2026, 1, 1, tzinfo=UTC)
        db.add(LeaderboardProfile(
            account_id=account_id, is_participating=True, consent_at=consent, ranking_visible_at=consent,
            consent_version=LEADERBOARD_CONSENT_VERSION,
        ))
    base = [
        "botnote", "academic-replay", "--account", account_id,
        "--pass-archive", str(captures["pass.age"]), "--hub-archive", str(captures["hub.age"]),
    ]

    def run(key, *options):
        monkeypatch.setattr("sys.argv", base + ["--age-identity", str(key), *options])
        cli.main()
        return json.loads(capsys.readouterr().out)

    wrong_key = tmp_path / "other-identity"
    subprocess.run(["age-keygen", "-o", str(wrong_key)], check=True, capture_output=True)
    before = _counts()
    try:
        with pytest.raises(SystemExit):
            run(wrong_key, "--apply")
    finally:
        wrong_key.unlink(missing_ok=True)
    assert _counts() == before
    dry = run(identity)
    assert dry == run(identity)
    assert _counts() == before
    first = run(identity, "--apply")
    retry = run(identity, "--apply")
    assert first["result"] == retry["result"] == dry["result"]
    assert first["diff"] == dry["diff"]
    assert retry["diff"]["changes"] == []
    assert _counts() == (2, 1, 4, 1, 0)


def test_retention_expires_after_thirty_days_and_keeps_a_rotated_capture(capture, monkeypatch, tmp_path):
    directory, old_key, _ = capture
    old_recipient = get_settings().academic_archive_recipient
    initial = datetime(2026, 1, 1, 12, tzinfo=UTC)
    monkeypatch.setattr(academic_archive, "utcnow", lambda: initial)
    fixture = (FIXTURES / "pass.html").read_bytes()
    source = {"source": "pass", "operation_id": "a" * 32, "body": fixture, "encoding": "utf-8"}
    old = academic_archive.capture_academic_response(directory, old_recipient, **source)
    rotated_key = tmp_path / "rotated-identity"
    subprocess.run(["age-keygen", "-o", str(rotated_key)], check=True, capture_output=True)
    rotated_recipient = subprocess.check_output(["age-keygen", "-y", str(rotated_key)], text=True).strip()
    try:
        rotation = initial + timedelta(days=29)
        expires = initial + timedelta(days=30)
        monkeypatch.setattr(academic_archive, "utcnow", lambda: rotation)
        new = academic_archive.capture_academic_response(directory, rotated_recipient, **source)
        assert academic_archive.open_academic_archive(old, old_key, now=rotation).body == fixture
        with pytest.raises(academic_archive.AcademicArchiveError):
            academic_archive.open_academic_archive(old, rotated_key, now=rotation)
        assert academic_archive.purge_academic_archive(
            directory, now=expires - timedelta(microseconds=1),
        ) == 0
        with pytest.raises(academic_archive.AcademicArchiveError, match="expirée"):
            academic_archive.open_academic_archive(old, old_key, now=expires)
        assert academic_archive.purge_academic_archive(directory, now=expires) == 1
        assert not old.exists()
        assert academic_archive.open_academic_archive(new, rotated_key, now=expires).body == fixture
    finally:
        rotated_key.unlink(missing_ok=True)


def test_hub_capture_failure_preserves_previous_publication_in_worker(
    capture, monkeypatch, archive_web_client,
):
    directory, _key, responses = capture
    response = _login(archive_web_client)
    assert response.status_code == 200
    account_id = response.json()["account"]["id"]
    with SessionLocal.begin() as db:
        account = db.get(Account, account_id)
        account.campus = "rennes"
        account.program = "FIP"
        account.promotion_year = 2028
        account.official_first_name = "Fictif"
        account.official_last_name = "Synthétique"
        account.ue_metadata_refresh_requested_at = utcnow() + timedelta(seconds=1)
        account.telegram_enabled = True
        account.encrypted_telegram_token = "synthetic"
        account.encrypted_telegram_chat_id = "synthetic"
        db.flush()
        join_leaderboard(db, account, consent_version=LEADERBOARD_CONSENT_VERSION)
        expected = db.get(LeaderboardProfile, account_id).published_score

    original = imt.ImtPassClient._get

    def get(self, url, **options):
        if url == RESULTS:
            monkeypatch.setitem(get_settings().__dict__, "academic_archive_dir", directory / "absent")
        return original(self, url, **options)

    monkeypatch.setattr(imt.ImtPassClient, "_get", get)
    responses[REPORT]._content = responses[REPORT].content.replace(
        b"</table>", b"<tr><td>Nouveau</td><td>/20</td><td>1</td><td>19</td></tr></table>",
    )
    key = RecipientPrivateKey.from_raw_bytes(b"\x42" * 32)
    keyring = RecipientPrivateKeyring([(key.key_id, key)], active_key_id=key.key_id)
    purpose = PurposeCredentials(public_key=key.public_key, private_keyring=keyring)
    runtime = build_sync_runtime_context(SyncWorkerCredentials(credential=purpose, service_session=purpose))
    reservation = reserve_sync_request(account_id, actor="owner", enforce_cooldown=False)
    before = _counts()
    assert process_one("sync", sync_runtime=runtime)
    assert len(list(directory.glob("*.age"))) == 3
    assert _counts() == before
    with SessionLocal() as db:
        assert db.get(SyncRequest, reservation.request_id).status == "failed"
        assert db.get(LeaderboardProfile, account_id).published_score == expected


def test_retention_runs_under_each_writer_owner(capture, monkeypatch, capsys):
    root, _, _ = capture
    repo = Path(__file__).resolve().parents[2] / "deploy"

    def service_identity(name):
        service = (repo / f"botnote-{name}.service").read_text()
        return {line for line in service.splitlines() if line.startswith(("User=", "EnvironmentFile="))}

    assert service_identity("web") == service_identity("scheduler")
    assert "User=botnote-sync" in service_identity("sync-worker")
    initial = datetime(2026, 1, 1, tzinfo=UTC)
    monkeypatch.setattr(academic_archive, "utcnow", lambda: initial)
    body = (FIXTURES / "pass.html").read_bytes()
    settings = get_settings()
    captures = {}
    for owner in ("web-scheduler", "sync", "custom-web-owner"):
        directory = root / owner
        directory.mkdir(mode=0o700)
        captures[owner] = academic_archive.capture_academic_response(
            directory, settings.academic_archive_recipient, source="pass",
            operation_id="a" * 32, body=body, encoding="utf-8",
        )
    monkeypatch.setattr(academic_archive, "utcnow", lambda: initial + timedelta(days=30))

    monkeypatch.setattr(settings, "academic_archive_dir", captures["web-scheduler"].parent)
    worker_runtime.maintenance_cycle()
    assert not captures["web-scheduler"].exists() and captures["sync"].exists()

    stop = Event()
    monkeypatch.setattr(worker_runtime, "_write_worker_heartbeat", lambda *_args, **_kwargs: None)

    def finish_sync_cycle(kind, **_kwargs):
        if kind == "sync":
            stop.set()
        return False

    monkeypatch.setattr(worker_runtime, "process_one", finish_sync_cycle)
    monkeypatch.setattr(settings, "academic_archive_dir", captures["sync"].parent)
    worker_runtime._run_worker(
        "sync", stop=stop, runtime_details=worker_runtime.ISOLATED_SYNC_RUNTIME_DETAILS,
        sync_runtime=object(),
    )
    assert not captures["sync"].exists()

    custom = captures["custom-web-owner"]
    uid = academic_archive.os.geteuid()
    with monkeypatch.context() as other_owner:
        other_owner.setattr(academic_archive.os, "geteuid", lambda: uid + 1)
        with pytest.raises(academic_archive.AcademicArchiveError, match="appartenir au processus"):
            academic_archive.purge_academic_archive(custom.parent)
    assert custom.exists()
    monkeypatch.setattr(settings, "academic_archive_dir", custom.parent)
    monkeypatch.setattr(cli, "configure_json_logging", lambda **_kwargs: None)
    monkeypatch.setattr("sys.argv", ["botnote", "academic-archive-prune"])
    cli.main()
    assert json.loads(capsys.readouterr().out) == {"expired_captures_removed": 1}
    assert not custom.exists()
