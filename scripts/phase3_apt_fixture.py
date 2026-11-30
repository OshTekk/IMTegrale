"""Seed the 0029 checkpoint database and serve its isolated calendar fixture."""

import hashlib
import ssl
import sys
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlsplit


ACCOUNT = "phase3-synthetic-account"
URL = "https://inpass.imt-atlantique.fr/passcal/getics?login=queue%40imta.fr&check=" + "a" * 32
CALENDAR = (
    "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//BotNote Synthetic//EN\r\n"
    "BEGIN:VEVENT\r\nUID:maintenance-fixture\r\nDTSTAMP:20261101T080000Z\r\n"
    "DTSTART:20270101T080000Z\r\nDTEND:20270101T090000Z\r\n"
    "SUMMARY:Synthetic Calendar\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
).encode()


class AdmissionGate:
    def __init__(self, app, closed):
        self.app = app
        self.closed = closed

    async def __call__(self, scope, receive, send):
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1013})
            return
        if scope["type"] == "http" and not (
            self.closed.is_file() and scope["method"] == "GET"
            and scope["path"] in {"/health/live", "/health/ready"}
        ):
            await send({
                "type": "http.response.start", "status": 503,
                "headers": [(b"content-length", b"0")],
            })
            await send({"type": "http.response.body", "body": b""})
            return
        await self.app(scope, receive, send)


def guarded_app():
    from app.main import app

    return AdmissionGate(app, Path("/var/lib/botnote-phase3/admission-closed"))


def seed():
    from sqlalchemy import text

    from app.database import SessionLocal
    from app.models import Account, CalendarSubscription, Note
    from app.models_operations import DurableJob
    from app.security import cipher_for

    now = datetime.now(UTC)
    with SessionLocal.begin() as session:
        session.add(Account(id=ACCOUNT, imt_username="queue@example.test", display_name="Fixture"))
        session.flush()
        session.add(Note(
            id="phase3-synthetic-note", account_id=ACCOUNT, source="pass", source_key="fixture",
            ue_code="FIX101", raw_label="Fixture", raw_score=14,
        ))
        session.add(CalendarSubscription(
            account_id=ACCOUNT, encrypted_url=cipher_for().encrypt(URL, context=f"calendar-feed:{ACCOUNT}"),
            url_digest=hashlib.sha256(URL.encode()).hexdigest(), account_hint="queue@example.test",
            next_refresh_at=now,
        ))
        session.add(DurableJob(
            id="phase3-synthetic-calendar", account_id=ACCOUNT, kind="calendar",
            status="queued", idempotency_key="phase3-calendar", payload={"due_at": now.isoformat()},
        ))
        session.execute(text("SELECT nextval('pass_system_state_id_seq')"))


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != URL.removeprefix("https://" + urlsplit(URL).hostname):
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/calendar")
        self.send_header("Content-Length", str(len(CALENDAR)))
        self.end_headers()
        self.wfile.write(CALENDAR)
        print("calendar fetched", flush=True)

    def log_message(self, *_):
        # Drop query parameters and certificate material from the evidence.
        return


if __name__ == "__main__":
    if sys.argv[1:] == ["seed"]:
        seed()
    elif len(sys.argv) == 4 and sys.argv[1] == "serve":
        server = HTTPServer(("192.0.0.9", 443), Fixture)
        tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        tls.load_cert_chain(*sys.argv[2:])
        server.socket = tls.wrap_socket(server.socket, server_side=True)
        server.serve_forever()
    else:
        raise SystemExit(2)
