import json
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
import requests
from app.database import SessionLocal
from app.models import AcademicImport, Account, Note, SyncRequest, UeSetting
from app.services.dashboard import calculate_ues
from app.services.imt import PASS_REPORT_URL, ImtFetchError, ImtPassClient, PassEntry, parse_pass_export
from app.services.jobs import process_one
from sqlalchemy import select

from tests.conftest import csrf_headers
from tests.test_sync_control import clear_cooldown, login_owner

GOLDEN = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "golden"


def _grades(entries):
    return calculate_ues([
        Note(
            source="pass", ue_code=entry.ue_code, source_key=str(index), raw_label=entry.label,
            raw_score=Decimal(str(entry.score)), raw_coefficient=Decimal(str(entry.coefficient)),
            raw_is_resit=entry.is_resit,
        )
        for index, entry in enumerate(entries)
    ], [])


def test_pass_keeps_parent_and_weighted_average_across_pages():
    entries = parse_pass_export((GOLDEN / "pass-multipages.html").read_text())
    ues = {ue["code"]: ue["average"] for ue in _grades(entries)}
    assert ues.get("ELP110") == 11.68 and "ELP111" not in ues, ues
    assert len(entries) == 4
    assert sum(entry.coefficient for entry in entries) == 100


def test_pass_rejects_truncated_report():
    with pytest.raises(ImtFetchError, match="rapport PASS incomplet"):
        parse_pass_export((GOLDEN / "pass-tronque.html").read_text())


@pytest.mark.parametrize("file", ["pass-multipages.html", "pass-tronque.html"])
def test_pass_connector_requests_complete_ssrs_render_and_validates_response(monkeypatch, file):
    calls = []

    def get(url, **_kwargs):
        calls.append(url)
        response = requests.Response()
        response.url = url
        response.status_code = 200
        response.encoding = "utf-8"
        response._content = (
            br"""'ExportUrlBase':'/OpDotNet/export?Execution=fixture\u0026rc%3ASection=1'"""
            if url == PASS_REPORT_URL else (GOLDEN / file).read_bytes()
        )
        return response

    client = ImtPassClient()
    monkeypatch.setattr(client, "_get", get)
    captured = []
    monkeypatch.setattr(client, "_capture_academic_response", lambda *_args, **_kw: captured.append(True))
    if file == "pass-tronque.html":
        with pytest.raises(ImtFetchError, match="rapport PASS incomplet"):
            client.fetch_entries_authenticated()
        assert captured == []
    else:
        assert len(client.fetch_entries_authenticated()) == 4
        assert captured == [True]
    assert calls == [
        PASS_REPORT_URL,
        "https://pass.imt-atlantique.fr/OpDotNet/export"
        "?Execution=fixture&Format=HTML4.0&rc%3ASection=0&rc%3AToolbar=false",
    ]


def test_pass_rejects_unmarked_export_when_viewer_announces_more_pages(monkeypatch):
    def get(url, **_kwargs):
        response = requests.Response()
        response.url = url
        response.status_code = 200
        response._content = (
            b'<div><input id="ReportViewer_CurrentPage" value="1"><span>sur 2 ?</span></div>'
            b'<script>{"ExportUrlBase":"/OpDotNet/export"}</script>'
            if url == PASS_REPORT_URL else (GOLDEN / "pass-rattrapages.html").read_bytes()
        )
        return response

    client = ImtPassClient()
    monkeypatch.setattr(client, "_get", get)
    captured = []
    monkeypatch.setattr(client, "_capture_academic_response", lambda *_args, **_kw: captured.append(True))
    with pytest.raises(ImtFetchError, match="rapport PASS incomplet"):
        client.fetch_entries_authenticated()
    assert captured == []


def test_pass_does_not_attach_an_ambiguous_group_to_the_previous_ue():
    html = (GOLDEN / "pass-rattrapages.html").read_text().replace(
        "Evaluation SIT150", "Libellé de l'Evaluation SIT150"
    )
    with pytest.raises(ImtFetchError, match="ambigu"):
        parse_pass_export(html)


@pytest.mark.parametrize(("prefix", "children"), [("MGP", 3), ("RES", 3), ("MTS", 2), ("INF", 2)])
def test_pass_keeps_other_documented_subcodes_in_parent(prefix, children):
    html = (GOLDEN / "pass-multipages.html").read_text().replace("ELP", prefix)
    if children == 2:
        html = "\n".join(line for line in html.splitlines() if f"{prefix}113" not in line)
        html = html.replace("10,00", "15,00")
    entries = parse_pass_export(html)
    assert len(entries) == children + 1
    assert {entry.ue_code for entry in entries} == {f"{prefix}110"}


@pytest.mark.parametrize(
    ("original", "replacement", "error"),
    [
        ("2 sur 2</div>", "3 sur 3</div>", "rapport PASS incomplet"),
        ("2 sur 2</div>", "2 sur 2 ?</div>", "rapport PASS incomplet"),
        ("70,00", "60,00", "coefficients"),
        ("CC ELP112", "CC RES112", "détachée"),
    ],
)
def test_pass_rejects_inconsistent_structure(original, replacement, error):
    html = (GOLDEN / "pass-multipages.html").read_text()
    with pytest.raises(ImtFetchError, match=error):
        parse_pass_export(html.replace(original, replacement))


def test_pass_preserves_sit_retake_coefficients_and_grades():
    entries = parse_pass_export((GOLDEN / "pass-rattrapages.html").read_text())
    assert [(e.ue_code, e.label, e.coefficient) for e in entries if e.is_resit] == [
        ("SIT140", "RAT1 SIT140", 1), ("SIT150", "RAT1 SIT150", 1),
    ]
    assert {ue["code"]: ue["average"] for ue in _grades(entries)} == {"SIT140": 12, "SIT150": 13}


def test_dashboard_uses_latest_published_competences_even_after_pass_failure(client, monkeypatch):
    monkeypatch.setattr(
        ImtPassClient, "fetch_entries",
        lambda *_: [PassEntry("ABC123", "Examen fictif", 12, 1, False)],
    )
    account_id = login_owner(client, "fixtures-sources@example.test")
    fixture = json.loads((GOLDEN / "academic-freshness.json").read_text())
    pass_at = datetime.fromisoformat(fixture["pass"])
    complete_at = datetime.fromisoformat(fixture["competences_last_complete"])
    partial_at = datetime.fromisoformat(fixture["competences_partial"])
    failed_at = datetime.fromisoformat(fixture["pass_failure"])
    with SessionLocal.begin() as db:
        account = db.get(Account, account_id)
        # Move the fixture beyond the synthetic login generated by login_owner.
        shift = account.last_successful_sync_at.replace(tzinfo=pass_at.tzinfo) - pass_at + timedelta(days=1)
        pass_at, complete_at, partial_at, failed_at = (
            date + shift for date in (pass_at, complete_at, partial_at, failed_at)
        )
        account.last_successful_sync_at = pass_at
        account.ue_metadata_refreshed_at = complete_at
        db.add(AcademicImport(
            account_id=account_id, recorded_at=partial_at, pass_digest="0" * 64,
            competences_digest="1" * 64, competences_status="partial",
        ))
        db.add(SyncRequest(
            account_id=account_id, actor="owner", status="failed", accepted_at=failed_at,
            idempotency_digest="2" * 64,
            completed_at=failed_at, lease_expires_at=failed_at, error_code="SYNC_UPSTREAM_FAILED",
        ))
        for code in fixture["competences_ues"]:
            db.add(UeSetting(
                account_id=account_id, code=code, title="UE fictive", credits_ects=2,
                metadata_source="competences", metadata_refreshed_at=partial_at, official_grade="A",
            ))

    response = client.get("/api/v1/dashboard")
    assert response.status_code == 200
    dashboard = response.json()
    sources = dashboard["account"]["manual_sync"]["sources"]
    assert sources["pass"]["state"] == "failed"
    assert datetime.fromisoformat(sources["pass"]["refreshed_at"]).replace(tzinfo=pass_at.tzinfo) == pass_at
    assert sources["competences"]["state"] == "partial", sources["competences"]
    source_date = sources["competences"]["refreshed_at"]
    by_code = {ue["code"]: ue for ue in dashboard["ues"]}
    for code in fixture["competences_ues"]:
        ue = by_code[code]
        assert ue["grade_source"] == "competences"
        assert ue["metadata_refreshed_at"] == source_date


def test_truncation_preserves_stored_results_and_complete_report_repairs_phantom(
    client, monkeypatch, pass_session_runtime,
):
    # A previous importer split the observations for the same UE.
    previous = [
        PassEntry("ELP110", "CS ELP110", 9.19, 70, False),
        PassEntry("ELP111", "CC ELP113", 17.5, 10, False),
    ]
    monkeypatch.setattr(ImtPassClient, "fetch_entries", lambda *_: previous)
    account_id = login_owner(client, "fixture-report@example.test")
    before = client.get("/api/v1/dashboard").json()["account"]["manual_sync"]["sources"]["pass"]

    def synchronize(file):
        content = (GOLDEN / file).read_text()
        monkeypatch.setattr(ImtPassClient, "fetch_entries", lambda *_: parse_pass_export(content))
        clear_cooldown(account_id)
        response = client.post("/api/v1/sync", json={}, headers=csrf_headers(client))
        assert response.status_code == 202
        assert process_one("sync", sync_runtime=pass_session_runtime)
        return response.json()["request_id"]

    failed_request = synchronize("pass-tronque.html")
    with SessionLocal() as db:
        request = db.get(SyncRequest, failed_request)
        assert request.status == "failed"
        assert request.error_code == "PASS_REPORT_INCOMPLETE"
        assert len(db.scalars(select(Note).where(Note.account_id == account_id, ~Note.archived)).all()) == 2

    after = client.get("/api/v1/dashboard").json()["account"]
    assert after["manual_sync"]["sources"]["pass"] == {**before, "state": "failed"}
    assert "rapport PASS incomplet" in after["last_sync_error"]

    repaired_request = synchronize("pass-multipages.html")
    with SessionLocal() as db:
        assert db.get(SyncRequest, repaired_request).status == "succeeded"
        archived = db.scalars(select(Note).where(Note.account_id == account_id, Note.archived)).all()
        assert [note.ue_code for note in archived] == ["ELP111"]
    dashboard = client.get("/api/v1/dashboard").json()
    assert [(ue["code"], ue["average"]) for ue in dashboard["ues"]] == [("ELP110", 11.68)]


def test_first_login_reports_incomplete_pass_without_publishing(client, monkeypatch):
    content = (GOLDEN / "pass-tronque.html").read_text()
    monkeypatch.setattr(ImtPassClient, "fetch_entries", lambda *_: parse_pass_export(content))
    response = client.post(
        "/api/v1/auth/login/imt",
        json={"username": "fixture-incomplete@example.test", "password": "synthetic-password"},
    )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "PASS_REPORT_INCOMPLETE"
    with SessionLocal() as db:
        assert db.scalar(select(Account.id)) is None
        assert db.scalar(select(Note.id)) is None
