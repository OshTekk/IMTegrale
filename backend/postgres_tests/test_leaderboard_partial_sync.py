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
from app.models import AcademicImport, Account, Event, LeaderboardProfile, SyncRequest, UeSetting
from app.services.imt import (
    ImtFetchError,
    ImtPassClient,
    PassEntry,
    PassProfile,
    parse_competency_api_payload,
)
from app.services.jobs import process_one
from app.services.sync import finalize_sync_request
from app.services.sync_worker_credentials import (
    PurposeCredentials,
    SyncWorkerCredentials,
    build_sync_runtime_context,
)
from sqlalchemy import event, select, text
from tests.imt_test_client import ImtJourneyClient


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
    with ImtJourneyClient(app, base_url="https://postgres.test") as client:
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
            assert db.scalar(text("SELECT version_num FROM alembic_version")) == "0033"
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
        with SessionLocal() as db:
            batch = db.execute(text("""
                SELECT sync_request_id, pass_digest, competences_digest, competences_status
                FROM academic_imports WHERE account_id = :account
            """), {"account": account_id}).one()
            assert batch.sync_request_id is None
            assert len(batch.pass_digest) == len(batch.competences_digest) == 64
            assert batch.competences_status == "fresh"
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
            assert view["board"]["owner_rank"] == {"status": "ranked", "rank": 1}
            if metric == "average":
                assert view["board"]["simulation_ues"] == [
                    {"code": "ENT130", "average": 18.0, "credits": 5.0},
                    {"code": "MGP210", "average": 17.0, "credits": 2.0},
                    {"code": "SIT130", "average": 15.0, "credits": 4.0},
                ]

        if legacy_repair:
            return
        # Conflicting credits for an already covered PASS UE remain private even
        # when the next partial catalog omits the disputed code.
        rows[:] = [dict(base_row, credit_presente=""), _row("ENT130", 2, 5, "C")]
        board_selected = ThreadEvent()
        worker_committed = ThreadEvent()

        def before_board_notes(_conn, _cursor, statement, *_args):
            if "JOIN accounts" in statement and "FROM leaderboard_profiles" in statement:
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
        published = next(entry for entry in recovered["board"]["entries"] if entry["is_self"])
        notes.append(PassEntry("NEW111", "Examen", 10, 1, False))
        synchronize()
        with SessionLocal() as db:
            sync = db.scalar(
                select(SyncRequest)
                .where(SyncRequest.account_id == account_id)
                .order_by(SyncRequest.accepted_at.desc())
                .limit(1)
            )
            assert sync.result["competences"]["state"] == "fresh"
        retained = client.get("/api/v1/leaderboard").json()
        assert retained["state"] == "active"
        entry = next(entry for entry in retained["board"]["entries"] if entry["is_self"])
        assert (entry["score"], entry["verified_at"]) == (published["score"], published["verified_at"])

        with SessionLocal.begin() as db:
            account = db.get(Account, account_id)
            original_promotion = account.promotion_year
            account.promotion_year = original_promotion + 1
        assert client.get("/api/v1/leaderboard").json()["state"] == "pending"
        with SessionLocal.begin() as db:
            db.get(Account, account_id).promotion_year = original_promotion

        rows.append(_row("NEW111", 3, 2, "E"))
        synchronize()
        published = client.get("/api/v1/leaderboard").json()
        entry = next(entry for entry in published["board"]["entries"] if entry["is_self"])
        assert entry["score"] < 3.93

        with SessionLocal() as db:
            imports_before = db.scalar(text("SELECT count(*) FROM academic_imports"))
            changes_before = db.scalar(text("SELECT count(*) FROM academic_changes"))
        synchronize()
        with SessionLocal() as db:
            assert db.scalar(text("SELECT count(*) FROM academic_imports")) == imports_before + 1
            assert db.scalar(text("SELECT count(*) FROM academic_changes")) == changes_before
            revisions = db.execute(text("""
                SELECT revision, previous_digest, revision_digest
                FROM academic_changes WHERE source = 'competences' AND entity_key = 'SIT130'
                ORDER BY revision
            """)).all()
            assert len(revisions) >= 3
            assert revisions[0][:2] == (1, None)
            assert all(
                next_row[0] == row[0] + 1 and next_row[1] == row[2]
                for row, next_row in zip(revisions, revisions[1:], strict=False)
            )
            imports_before += 1

        published = client.get("/api/v1/leaderboard").json()
        notes.append(PassEntry("NEW111", "Deuxième examen", 19, 1, False))
        with SessionLocal.begin() as db:
            account = db.get(Account, account_id)
            account.telegram_enabled = True
            account.encrypted_telegram_token = "synthetic"
            account.encrypted_telegram_chat_id = "synthetic"

        rollback_injected = False

        def fail_publication(*args, **kwargs):
            nonlocal rollback_injected
            if kwargs["status"] == "succeeded":
                db = args[0]
                db.flush()
                assert db.scalar(text("SELECT count(*) FROM academic_imports")) == imports_before + 1
                assert db.scalar(text("SELECT count(*) FROM academic_changes")) == changes_before + 1
                assert db.scalar(text("SELECT count(*) FROM notification_outbox")) == 1
                profile = db.get(LeaderboardProfile, account_id)
                assert profile.published_score["note_count"] == 5
                batch = db.get(AcademicImport, profile.published_import_id)
                assert batch.account_id == account_id and batch.sync_request_id == args[2].id
                rollback_injected = True
                raise RuntimeError("synthetic rollback")
            return finalize_sync_request(*args, **kwargs)

        with patch("app.services.sync.finalize_sync_request", side_effect=fail_publication):
            synchronize()
        assert rollback_injected
        with SessionLocal() as db:
            assert db.scalar(text("SELECT count(*) FROM academic_imports")) == imports_before
            assert db.scalar(text("SELECT count(*) FROM academic_changes")) == changes_before
            assert db.scalar(text("SELECT count(*) FROM notification_outbox")) == 0
        assert client.get("/api/v1/leaderboard").json()["board"]["entries"] == published["board"]["entries"]

        # An erase which starts while the first score is being published must
        # clear the projection even if its pre-commit version is still NULL.
        projection_fields = (
            "published_import_id", "published_score", "published_verified_at",
            "published_segment", "published_score_blocked", "published_simulation_basis_digest",
        )
        with SessionLocal.begin() as db:
            profile = db.get(LeaderboardProfile, account_id)
            snapshot = {field: getattr(profile, field) for field in projection_fields}
            for field in projection_fields:
                setattr(profile, field, None)
        erase_read = ThreadEvent()

        def before_erase_read(_conn, _cursor, statement, *_args):
            if "FROM leaderboard_profiles" in statement and "FOR UPDATE" in statement:
                erase_read.set()

        def after_erase_read(_conn, _cursor, statement, *_args):
            if "FROM leaderboard_profiles" in statement and "FOR UPDATE" not in statement:
                erase_read.set()

        with ThreadPoolExecutor(max_workers=1) as executor:
            with SessionLocal.begin() as db:
                profile = db.get(LeaderboardProfile, account_id, with_for_update=True)
                for field, value in snapshot.items():
                    setattr(profile, field, value)
                db.flush()
                event.listen(engine, "before_cursor_execute", before_erase_read)
                event.listen(engine, "after_cursor_execute", after_erase_read)
                try:
                    erasing = executor.submit(
                        client.delete, "/api/v1/leaderboard/data", headers=_headers(client),
                    )
                    assert erase_read.wait(timeout=10)
                finally:
                    event.remove(engine, "before_cursor_execute", before_erase_read)
                    event.remove(engine, "after_cursor_execute", after_erase_read)
            assert erasing.result(timeout=10).status_code == 200
        with SessionLocal() as db:
            profile = db.get(LeaderboardProfile, account_id)
            assert all(getattr(profile, field) is None for field in projection_fields)
