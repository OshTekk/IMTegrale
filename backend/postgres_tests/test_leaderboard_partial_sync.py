from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event as ThreadEvent
from unittest.mock import patch

import pytest
from app import cli
from app.config import get_settings
from app.crypto import RecipientPrivateKey, RecipientPrivateKeyring
from app.database import SessionLocal, engine, utcnow
from app.main import app
from app.models import Account, Event, LeaderboardProfile, SyncRequest, UeSetting
from app.services.imt import (
    ImtFetchError,
    ImtPassClient,
    PassEntry,
    PassProfile,
    parse_competency_api_payload,
)
from app.services.jobs import process_one
from app.services.sync_worker_credentials import (
    PurposeCredentials,
    SyncWorkerCredentials,
    build_sync_runtime_context,
)
from fastapi.testclient import TestClient
from sqlalchemy import event, select, text


def _row(code, semester, credits, grade):
    return {
        "nom": f"UE synthétique {code}",
        "semestre": f"Semestre {semester}",
        "valide": "Validé",
        "code": f"FIP-{code}-BR-2026",
        "grade_calcule": grade,
        "credit_calcule": credits,
        "credit_presente": credits,
    }


def _headers(client):
    return {
        "Origin": "https://postgres.test",
        "X-CSRF-Token": client.cookies["__Host-botnote_csrf"],
    }


@pytest.mark.parametrize("legacy_repair", [False, True], ids=["worker", "legacy-repair"])
def test_partial_competences_restores_both_rankings_without_new_consent(monkeypatch, capsys, legacy_repair):
    monkeypatch.setattr(get_settings(), "pass_quiet_period_seconds", 0)
    monkeypatch.setattr(get_settings(), "pass_hourly_quota", 12)
    private_key = RecipientPrivateKey.from_raw_bytes(b"\x42" * 32)
    keyring = RecipientPrivateKeyring([(private_key.key_id, private_key)], active_key_id=private_key.key_id)
    purpose = PurposeCredentials(public_key=private_key.public_key, private_keyring=keyring)
    runtime = build_sync_runtime_context(SyncWorkerCredentials(credential=purpose, service_session=purpose))
    base_row = _row("SIT130", 2, 4, "B")
    rows = [base_row]
    notes = [PassEntry("SIT130", "Examen", 15, 1, False)]

    def fetch(portal, *_args, **_kwargs):
        portal.last_profile = PassProfile("Rennes", "FIP", 2028, "Fixture", "Student")
        portal.last_competency_attempted = portal.include_competencies_on_fetch
        try:
            portal.last_competency_ues = parse_competency_api_payload(
                {"data": rows}, diagnostics=portal.competency_diagnostics
            )
        except ImtFetchError:
            portal.last_competency_ues = None
        return notes

    monkeypatch.setattr(ImtPassClient, "fetch_entries", fetch)
    with TestClient(app, base_url="https://postgres.test") as client:
        login = client.post(
            "/api/v1/auth/login/imt",
            json={"username": "fixture@imt-atlantique.fr", "password": "correct-password"},
        )
        assert login.status_code == 200, login.text
        account_id = login.json()["account"]["id"]
        version = client.get("/api/v1/leaderboard").json()["consent_version"]
        joined = client.post(
            "/api/v1/leaderboard/participation",
            json={"consent_version": version, "acknowledge_visibility": True, "acknowledge_wait": True},
            headers=_headers(client),
        )
        assert joined.status_code == 201, joined.text
        with SessionLocal.begin() as db:
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == "0029"
            account = db.get(Account, account_id)
            account.sync_cooldown_until = None
            profile = db.get(LeaderboardProfile, account_id)
            profile.ranking_visible_at = utcnow() - timedelta(seconds=1)
            consent = (
                profile.consent_at,
                profile.consent_version,
                profile.joined_at,
                profile.ranking_visible_at,
            )
            generation = account.ue_metadata_refreshed_at
        before = client.get("/api/v1/leaderboard").json()
        assert any(entry["is_self"] for entry in before["board"]["entries"])

        rows[:] = [_row("ENT130", 2, 5, "A"), _row("MGP210", 3, 2, "A"), _row("ZZZ999", 3, "", "B")]
        if legacy_repair:
            rows.append(base_row)
        notes.extend(
            [PassEntry("ENT130", "Examen", 18, 1, False), PassEntry("MGP210", "Examen", 17, 1, False)]
        )

        def synchronize():
            with SessionLocal.begin() as db:
                db.get(Account, account_id).sync_cooldown_until = None
            queued = client.post("/api/v1/sync", json={}, headers=_headers(client))
            assert queued.status_code == 202, queued.text
            assert process_one("sync", sync_runtime=runtime)

        def repair(expected, *options):
            monkeypatch.setattr(
                "sys.argv", ["botnote", "leaderboard-repair", "--account", account_id, *options]
            )
            cli.main()
            assert capsys.readouterr().out.strip() == f'{{"outcome": "{expected}"}}'

        if legacy_repair:
            # Replay the deployed 0029 behavior at the reconciliation boundary.
            with patch(
                "app.services.sync.reconcile_participating_leaderboard_basis", return_value="unchanged"
            ):
                synchronize()
            repair("would_refresh")
            with SessionLocal() as db:
                assert db.get(LeaderboardProfile, account_id).score_ects_basis == {"SIT130": 4}
            repair("refreshed", "--apply")
            with SessionLocal() as db:
                updated_at = db.get(LeaderboardProfile, account_id).updated_at
            repair("unchanged", "--apply")
            with SessionLocal() as db:
                assert db.get(LeaderboardProfile, account_id).updated_at == updated_at
                events = list(db.scalars(select(Event).where(Event.kind == "leaderboard:basis_refreshed")))
                assert [event.payload["operation"] for event in events] == ["legacy_partial_repair"]
        else:
            synchronize()
        dashboard = client.get("/api/v1/dashboard").json()
        source = dashboard["account"]["manual_sync"]["sources"]["competences"]
        assert (source["state"], source["accepted"], source["invalid_credits"]) == (
            "partial",
            3 if legacy_repair else 2,
            1,
        )
        assert {ue["code"]: ue["credits_ects"] for ue in dashboard["ues"]} == {
            "SIT130": 4,
            "ENT130": 5,
            "MGP210": 2,
        }
        with SessionLocal() as db:
            profile = db.get(LeaderboardProfile, account_id)
            assert profile.is_participating
            assert consent == (
                profile.consent_at,
                profile.consent_version,
                profile.joined_at,
                profile.ranking_visible_at,
            )
            assert db.get(Account, account_id).ue_metadata_refreshed_at == generation
        for metric, expected in [("gpa", 3.93), ("average", 16.73)]:
            view = client.get("/api/v1/leaderboard", params={"metric": metric}).json()
            assert view["state"] == "active"
            assert [entry["score"] for entry in view["board"]["entries"] if entry["is_self"]] == [expected]

        if legacy_repair:
            return
        # Conflicting credits for an already covered PASS UE remain private even
        # when the next partial catalog omits the disputed code.
        rows[:] = [dict(base_row, credit_presente=""), _row("ENT130", 2, 5, "C")]
        board_selected = ThreadEvent()
        worker_committed = ThreadEvent()

        def before_board_notes(_conn, _cursor, statement, *_args):
            if "FROM notes" in statement and "notes.account_id IN" in statement:
                board_selected.set()
                assert worker_committed.wait(timeout=10)

        event.listen(engine, "before_cursor_execute", before_board_notes)
        try:
            with ThreadPoolExecutor(max_workers=1) as executor:
                reading = executor.submit(client.get, "/api/v1/leaderboard")
                try:
                    assert board_selected.wait(timeout=10)
                    synchronize()
                finally:
                    worker_committed.set()
                board = reading.result(timeout=10).json()["board"]
                assert [entry["score"] for entry in board["entries"] if entry["is_self"]] == [3.93]
        finally:
            event.remove(engine, "before_cursor_execute", before_board_notes)
        for next_rows in (None, [_row("ENT130", 2, 5, "A")]):
            if next_rows is not None:
                rows[:] = next_rows
                synchronize()
            waiting = client.get("/api/v1/leaderboard").json()
            assert waiting["state"] == "pending"
            assert waiting["publication"] == {"wait_complete": True, "score_ready": False}
            assert waiting["board"] is None
            assert waiting["can_withdraw"] and waiting["can_delete_data"]
            with SessionLocal() as db:
                profile = db.get(LeaderboardProfile, account_id)
                assert profile.is_participating
                assert profile.score_ects_basis == {"SIT130": 4, "ENT130": 5, "MGP210": 2}
                assert consent == (
                    profile.consent_at,
                    profile.consent_version,
                    profile.joined_at,
                    profile.ranking_visible_at,
                )
                setting = db.scalar(
                    select(UeSetting).where(UeSetting.account_id == account_id, UeSetting.code == "SIT130")
                )
                assert setting.metadata_refreshed_at is None
                assert setting.credits_ects == 4

        rows[:] = [base_row, _row("ZZZ999", 3, "", "B")]
        synchronize()
        recovered = client.get("/api/v1/leaderboard").json()
        assert recovered["state"] == "active"
        assert any(entry["is_self"] for entry in recovered["board"]["entries"])

        rows[:] = [_row("ENT130", 2, 5, "A"), _row("MGP210", 3, 2, "A"), base_row]
        notes.append(PassEntry("NEW111", "Examen", 15, 1, False))
        synchronize()
        with SessionLocal() as db:
            sync = db.scalar(
                select(SyncRequest)
                .where(SyncRequest.account_id == account_id)
                .order_by(SyncRequest.accepted_at.desc())
                .limit(1)
            )
            assert sync.result["competences"]["state"] == "fresh"
        assert client.get("/api/v1/leaderboard").json()["state"] == "pending"
