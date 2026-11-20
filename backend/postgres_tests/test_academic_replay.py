from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import pytest
import requests
from app import cli
from app.database import SessionLocal, engine
from app.models import Account, LeaderboardProfile
from app.services import academic_replay
from app.services.academic_replay import read_replay_batch, replay_academic_batch
from app.services.leaderboard import LEADERBOARD_CONSENT_VERSION
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session

FIXTURES = Path(__file__).parent / "fixtures" / "academic_replay"
FIRST_CAPTURE = "2026-01-01T12:00:00Z"
SECOND_CAPTURE = "2026-01-02T12:00:00Z"
THIRD_CAPTURE = "2026-01-03T12:00:00Z"


@pytest.fixture
def replay(monkeypatch, capsys):
    if engine.url.host is not None or not engine.url.query.get("host", "").startswith("/"):
        pytest.skip("Replay integration requires a private PostgreSQL Unix socket")
    def forbidden(*_args, **_kwargs):
        pytest.fail("Le rejeu ne doit pas utiliser de client HTTP")

    monkeypatch.setattr(requests.Session, "request", forbidden)
    with SessionLocal.begin() as db:
        account = Account(
            imt_username="learner@example.test", display_name="Fictif", campus="rennes",
            program="FIP", promotion_year=2028, telegram_enabled=True,
            encrypted_telegram_token="synthetic", encrypted_telegram_chat_id="synthetic",
        )
        db.add(account)
        db.flush()
        account_id = account.id
        db.add(LeaderboardProfile(
            account_id=account_id, is_participating=True, consent_version=LEADERBOARD_CONSENT_VERSION,
            consent_at=datetime(2026, 1, 1, tzinfo=UTC), ranking_visible_at=datetime(2026, 1, 1, tzinfo=UTC),
        ))

    def invoke(*options, pass_html=FIXTURES / "pass.html", hub_json=FIXTURES / "hub.json", at=FIRST_CAPTURE):
        command = [
            "botnote", "academic-replay", "--account", account_id,
            "--pass-html", str(pass_html), "--captured-at", at, "--parser-version", "1",
        ]
        if hub_json is not None:
            command.extend(["--hub-json", str(hub_json)])
        monkeypatch.setattr("sys.argv", command + list(options))
        cli.main()
        return json.loads(capsys.readouterr().out)

    return account_id, invoke


def _db_snapshot():
    with SessionLocal() as db:
        return (
            tuple(db.scalar(text(f"SELECT count(*) FROM {table}")) for table in (
                "notes", "ue_settings", "academic_imports", "academic_changes",
                "notification_outbox", "events",
            )),
            db.execute(text("SELECT last_value, is_called FROM events_id_seq")).one(),
        )


def test_dry_run_and_retry_have_a_stable_result(replay):
    account_id, run = replay
    before = _db_snapshot()
    dry_run = run()
    assert dry_run == run()
    assert _db_snapshot() == before
    assert dry_run["mode"] == "dry-run"
    assert dry_run["result"]["hub"]["counts"] == {"ues": 2, "blocs": 1, "acquis": 1}
    assert {change["entity_key"] for change in dry_run["diff"]["changes"]} >= {"bloc:B-01", "acquis:A-01"}
    assert dry_run["diff"]["score"]["after"]["average"] == 15.33
    applied = run("--apply")
    assert applied["result"] == dry_run["result"]
    assert applied["diff"] == dry_run["diff"]
    after = _db_snapshot()
    repeated = run("--apply")
    assert repeated["result"] == applied["result"]
    assert repeated["diff"]["changes"] == []
    assert _db_snapshot() == after
    assert after[0] == (2, 2, 1, 6, 0, 0)
    with SessionLocal() as db:
        profile = db.get(LeaderboardProfile, account_id)
        assert profile.published_verified_at == datetime.fromisoformat(FIRST_CAPTURE)


def test_partial_and_disputed_lots_keep_the_safe_publication(replay, tmp_path):
    account_id, run = replay
    original = run("--apply")
    partial = tmp_path / "partial.html"
    partial.write_text("""<table><tr><td>Evaluation SIT130</td></tr>
        <tr><td>Examen synthétique</td><td>/20</td><td>1</td><td>19</td></tr></table>""")
    no_hub = run("--apply", "--partial-pass", pass_html=partial, hub_json=None, at=SECOND_CAPTURE)
    assert no_hub["diff"]["score"]["after"] == original["diff"]["score"]["after"]
    assert len(no_hub["diff"]["changes"]) == 1
    assert _db_snapshot()[0][0] == 2
    hub = json.loads((FIXTURES / "hub.json").read_text())
    hub["ues"]["data"][0]["credit_presente"] = "contesté"
    hub["blocs"]["data"][0]["nom"] = "Bloc révisé"
    del hub["acquis"]
    contested = tmp_path / "contested.json"
    contested.write_text(json.dumps(hub))
    disputed = run("--apply", "--partial-pass", pass_html=partial, hub_json=contested, at=THIRD_CAPTURE)
    assert disputed["result"]["hub"]["unverified_codes"] == ["SIT130"]
    assert disputed["diff"]["score"]["after"]["blocked"] is True
    changes = {row["entity_key"]: row for row in disputed["diff"]["changes"]}
    assert changes.keys() == {"SIT130", "bloc:B-01"}
    assert changes["bloc:B-01"]["revision"] == 2
    assert changes["bloc:B-01"]["previous_digest"] is not None
    before = _db_snapshot()
    assert run("--apply", "--partial-pass", pass_html=partial, hub_json=contested, at=THIRD_CAPTURE)[
        "result"
    ] == disputed["result"]
    assert _db_snapshot() == before
    with SessionLocal() as db:
        profile = db.get(LeaderboardProfile, account_id)
        assert profile.is_participating and profile.published_score_blocked
        previous = db.execute(text("""
            SELECT credits_ects, metadata_refreshed_at FROM ue_settings
            WHERE account_id = :account AND code = 'SIT130'
        """), {"account": account_id}).one()
        assert previous == (4, None)

    corrected = run("--apply", at="2026-01-04T12:00:00Z")
    assert corrected["diff"]["score"]["after"]["blocked"] is False
    assert corrected["diff"]["score"]["after"]["average"] == 15.33
    assert corrected["diff"]["score"]["after"]["verified_at"] == "2026-01-04T12:00:00+00:00"


@pytest.mark.parametrize("invalid", ["version", "block", "acquis", "empty-pass"])
def test_invalid_fixtures_cannot_write(replay, tmp_path, invalid):
    _account, run = replay
    before = _db_snapshot()
    options = {}
    args = ["--apply"]
    if invalid == "version":
        args.extend(["--parser-version", "unknown"])
    elif invalid in {"block", "acquis"}:
        hub = json.loads((FIXTURES / "hub.json").read_text())
        if invalid == "block":
            hub["blocs"]["data"].append(dict(hub["blocs"]["data"][0], nom="Définition contradictoire"))
        else:
            hub["acquis"]["data"][0]["bloc"] = "ABSENT"
        options["hub_json"] = tmp_path / "invalid.json"
        options["hub_json"].write_text(json.dumps(hub))
    else:
        options["pass_html"] = tmp_path / "empty.html"
        options["pass_html"].write_text("<html><form>Page synthétique de connexion</form></html>")
    with pytest.raises(SystemExit) as exc:
        run(*args, **options)
    assert exc.value.code != 0
    assert _db_snapshot() == before


def test_concurrent_replays_publish_the_batch_once(replay):
    account, _run = replay
    batch = read_replay_batch(
        FIXTURES / "pass.html", FIXTURES / "hub.json",
        captured_at=FIRST_CAPTURE, complete_pass=True, parser_version="1",
    )

    def apply():
        with SessionLocal.begin() as db:
            return replay_academic_batch(db, account_id=account, batch=batch, environment="test")

    with ThreadPoolExecutor(max_workers=2) as executor:
        first, second = (future.result() for future in (executor.submit(apply), executor.submit(apply)))

    assert first["result"] == second["result"]
    assert sorted(result["diff"]["already_imported"] for result in (first, second)) == [False, True]
    assert _db_snapshot()[0] == (2, 2, 1, 6, 0, 0)


@pytest.mark.parametrize("url", [
    "postgresql+psycopg://example.test/replay_test",
    "postgresql+psycopg:///replay_test?host=/path/to/local,example.test",
    "postgresql+psycopg:///replay_test?service=untrusted",
])
def test_offline_guard_rejects_potential_network_connections(url):
    unsafe = create_engine(url)

    @event.listens_for(unsafe, "do_connect")
    def forbidden(*_args, **_kwargs):
        pytest.fail("The guard must reject the URL before connecting")

    batch = read_replay_batch(
        FIXTURES / "pass.html", None, captured_at=FIRST_CAPTURE, complete_pass=True, parser_version="1",
    )
    with Session(unsafe) as db, pytest.raises(ValueError, match="socket Unix explicite"):
        replay_academic_batch(db, account_id="synthetic", batch=batch, environment="test")


def test_failed_replay_rolls_back_notes_journal_and_score(replay, monkeypatch):
    account, run = replay
    before = _db_snapshot()
    injected = False
    original = academic_replay.reconcile_participating_leaderboard_basis

    def fail_after_publication(db, *args, **kwargs):
        nonlocal injected
        original(db, *args, **kwargs)
        db.flush()
        assert db.scalar(text("SELECT count(*) FROM notes")) == 2
        assert db.scalar(text("SELECT count(*) FROM academic_imports")) == 1
        assert db.scalar(text("SELECT count(*) FROM academic_changes")) == 6
        assert db.get(LeaderboardProfile, account).published_score["average"] == 15.33
        injected = True
        raise ValueError("interruption synthétique après publication")

    monkeypatch.setattr(academic_replay, "reconcile_participating_leaderboard_basis", fail_after_publication)
    with pytest.raises(SystemExit) as exc:
        run("--apply")
    assert exc.value.code != 0
    assert injected
    assert _db_snapshot() == before
    with SessionLocal() as db:
        assert db.get(LeaderboardProfile, account).published_score is None
