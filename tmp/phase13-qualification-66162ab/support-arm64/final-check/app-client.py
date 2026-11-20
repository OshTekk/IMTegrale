import json
from pathlib import Path
import re
import subprocess
import sys
from time import monotonic, sleep

import psycopg
import requests

stage, socket_dir = sys.argv[1:3]
cert_dir = Path("/etc/botnote/mtls")
addr = "https://imtegrale.test:8443"
auth = addr + "/api/v1/auth"
portal_log = Path("/run/botnote-lab/portal.log")
public_key = Path("/etc/credstore/imt-login-request-public")
credential = {"username": "student@example.test", "password": "synthetic-password"}


def browser(cert="client"):
    session = requests.Session()
    session.trust_env = False
    session.verify = str(cert_dir / "ca.crt")
    if cert:
        session.cert = (str(cert_dir / (cert + ".crt")), str(cert_dir / (cert + ".key")))
    return session


def request(session, path, method="GET", **kwargs):
    return session.request(method, path, timeout=5, **kwargs)


def wait_live(session, version):
    end = monotonic() + 25
    while monotonic() < end:
        try:
            result = request(session, addr + "/health/live")
            if result.status_code == 200:
                assert result.json()["version"] == version, result.json()
                return
        except requests.ConnectionError:
            pass
        sleep(0.5)
    raise AssertionError("web readiness timeout")


def run(*args):
    subprocess.run(args, check=True)


def query(statement):
    with psycopg.connect(host=socket_dir, dbname="botnote_test", user="postgres") as db:
        return db.execute(statement).fetchone()[0]


with browser() as client:
    if stage != "candidate":
        wait_live(client, "4.8.0")
        assert request(client, auth + "/session").json() == {"authenticated": False}
        if stage == "baseline":
            fixture = {"username": "queue@example.test", "password": "synthetic-password"}
            result = request(client, auth + "/login/imt", "POST", json=fixture)
            assert result.status_code == 200 and result.json()["authenticated"], result.status_code
            assert request(client, addr + "/api/v1/dashboard").status_code == 200
            print(portal_log.read_text(), end="", flush=True)
        print(f"BOTNOTE_WEB_0029_LIVE_OK stage={stage}", flush=True)
        sys.exit(0)

    wait_live(client, "4.9.0")
    for cert in (None, "rogue"):
        command = [
            "openssl", "s_client", "-connect", "127.0.0.1:8443", "-servername", "imtegrale.test",
            "-verify_hostname", "imtegrale.test", "-CAfile", str(cert_dir / "ca.crt"),
            "-verify_return_error", "-tls1_2", "-msg", "-ign_eof",
        ]
        if cert:
            command += ["-cert", str(cert_dir / (cert + ".crt")), "-key", str(cert_dir / (cert + ".key"))]
        denied = subprocess.run(
            command, input="GET /health/live HTTP/1.1\r\nHost: imtegrale.test\r\nConnection: close\r\n\r\n",
            capture_output=True, text=True, timeout=5,
        )
        assert "Verify return code: 0 (ok)" in denied.stdout, denied.stderr
        assert not re.search(r"^HTTP/1\.[01] ", denied.stdout, re.MULTILINE)
        assert denied.returncode != 0 and any(
            reason in denied.stderr
            for reason in ("handshake failure", "unknown ca", "bad certificate", "unexpected eof while reading")
        ), denied.stderr
        offered = re.findall(r"^>>> TLS 1\.2, Handshake \[length ([0-9a-f]+)\], Certificate$",
                             denied.stdout, re.MULTILINE)
        assert len(offered) == 1 and (int(offered[0], 16) > 7) == bool(cert), offered
        print(f"BOTNOTE_MTLS_DENIED cert={cert or 'none'} before_http=true", flush=True)
    print("BOTNOTE_MTLS_TRUSTED_OK", flush=True)

    portal_log.write_text("")
    sessions_before = query("SELECT count(*) FROM web_sessions")
    start = monotonic()
    accepted = request(client, auth + "/login/imt", "POST", json=credential)
    duration = monotonic() - start
    assert accepted.status_code == 202, accepted.status_code
    assert duration <= 5
    ticket = {"ticket": accepted.json()["ticket"]}
    assert accepted.json()["expires_in"] == 300
    original_cookie = client.cookies.copy()
    assert query("SELECT count(*) FROM durable_jobs WHERE kind='imt_login' AND status='queued'") == 1
    payload = query("SELECT payload FROM durable_jobs WHERE kind='imt_login' AND status='queued'")
    assert credential["password"] not in json.dumps(payload)
    assert any("envelope" in key for key in payload), sorted(payload)
    assert query("SELECT count(*) FROM web_sessions") == sessions_before
    assert portal_log.read_text() == ""
    with browser() as other:
        assert request(other, auth + "/login/imt/result", "POST", json=ticket).status_code == 404
    assert request(client, auth + "/login/imt/result", "POST", json=ticket,
                   headers={"Origin": "https://other.example.test"}).status_code == 403
    assert request(client, auth + "/login/imt/result", "POST", json=ticket).json() == {"status": "pending"}
    print(f"BOTNOTE_HTTP_202_OK seconds={duration:.3f} jobs=1 sessions=0 portal_calls=0", flush=True)

    start = monotonic()
    run("systemctl", "start", "botnote-sync-worker.service")
    while monotonic() - start < 120:
        status = request(client, auth + "/login/imt/result", "POST", json=ticket)
        assert status.status_code == 200, status.status_code
        if status.json().get("authenticated"):
            break
        assert status.json() == {"status": "pending"}
        sleep(0.5)
    else:
        raise AssertionError("sync worker timeout")
    duration = monotonic() - start
    assert query("SELECT count(*) FROM notes WHERE ue_code='ABC123' AND raw_score=16 AND account_id=(SELECT id FROM accounts WHERE imt_username='student@example.test')") == 1
    assert query("SELECT count(*) FROM pass_service_sessions WHERE hpke_envelope IS NOT NULL AND account_id=(SELECT id FROM accounts WHERE imt_username='student@example.test')") == 1
    assert query("SELECT count(*) FROM web_sessions") == sessions_before + 1
    calls = portal_log.read_text()
    assert "POST cas.imt-atlantique.fr /cas/login\n" in calls
    assert "POST cas.imt-atlantique.fr /cas/hub\n" in calls
    with browser() as repeat:
        repeat.cookies = original_cookie
        assert request(repeat, auth + "/login/imt/result", "POST", json=ticket).status_code == 404
    print(f"BOTNOTE_LOGIN_IMPORT_OK seconds={duration:.3f} sessions=1 replay_denied=true", flush=True)
    run("bash", "/qualify/inspect.sh")

    run("systemctl", "stop", "botnote-sync-worker.service")
    backup_key = public_key.with_suffix(".saved")
    public_key.rename(backup_key)
    try:
        run("systemctl", "restart", "botnote-web.service")
        wait_live(client, "4.9.0")
        missing = request(client, auth + "/login/imt", "POST", json=credential)
        assert missing.status_code == 503 and "IMT_LOGIN_KEY_UNAVAILABLE" in missing.text
        assert query("SELECT count(*) FROM durable_jobs WHERE kind='imt_login' AND status='queued'") == 0
        assert portal_log.read_text() == calls
        assert request(client, addr + "/api/v1/dashboard").status_code == 200
        csrf = client.cookies["__Host-botnote_csrf"]
        assert request(client, auth + "/logout", "POST").status_code == 403
        assert request(client, auth + "/logout", "POST", headers={"X-CSRF-Token": csrf}).status_code == 200
        print("BOTNOTE_MISSING_KEY_OK http=503 jobs=0 portal_calls=0 dashboard=200 csrf_denial=403 logout=200",
              flush=True)
    finally:
        backup_key.rename(public_key)
        run("systemctl", "restart", "botnote-web.service")
    wait_live(client, "4.9.0")
    assert request(client, auth + "/login/imt", "POST", json=credential).status_code == 202
    assert portal_log.read_text() == calls
    print("BOTNOTE_ADMISSION_RESTORED http=202 portal_calls=0", flush=True)
    print(calls, end="", flush=True)
