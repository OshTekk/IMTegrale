from __future__ import annotations

from collections.abc import Callable

import pytest
from app.database import SessionLocal
from app.models import TafPreference
from app.routers import leaderboard as leaderboard_router
from app.services.imt import ImtPassClient
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from tests.conftest import csrf_headers
from tests.imt_test_client import ImtJourneyClient
from tests.test_leaderboard import (
    join,
    leaderboard_notes,
    make_visible,
    prepare_owner,
)

TAF_CODES = ["NetCloud", "ILSD", "OPE", "STAR", "Cyber", "COUAD", "SEH", "Dasci", "HEALTH", "TERO"]


def active_participant(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    username: str,
) -> str:
    monkeypatch.setattr(ImtPassClient, "fetch_entries", leaderboard_notes)
    account_id = prepare_owner(client, username)
    joined = join(client)
    assert joined["state"] == "pending"
    make_visible(account_id)
    assert client.get("/api/v1/leaderboard").json()["state"] == "active"
    return account_id


def replace(client: TestClient, wishes: list[dict]) -> dict:
    response = client.put(
        "/api/v1/leaderboard/taf-wishes",
        json={"wishes": wishes},
        headers=csrf_headers(client),
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_taf_catalog_and_empty_state_are_canonical(client: TestClient, monkeypatch) -> None:
    active_participant(client, monkeypatch, "taf-empty@imt-atlantique.fr")

    response = client.get("/api/v1/leaderboard/taf-wishes")

    assert response.status_code == 200
    body = response.json()
    assert [item["code"] for item in body["catalog"]] == TAF_CODES
    assert [item["category"] for item in body["catalog"]].count("CORE") == 4
    assert [item["category"] for item in body["catalog"]].count("COMPLEMENTARY") == 6
    assert {item["campus"] for item in body["catalog"]} == {"Rennes", "Brest"}
    assert body["wishes"] == []
    assert body["can_edit"] is True
    assert body["participant_state"] == "active"
    assert "affectation IMT Atlantique" in body["disclaimer"]


def test_replace_reorder_remove_all_and_idempotent_save(
    client: TestClient,
    monkeypatch,
) -> None:
    account_id = active_participant(client, monkeypatch, "taf-order@imt-atlantique.fr")

    saved = replace(
        client,
        [
            {"code": "Cyber", "rank": 1},
            {"code": "NetCloud", "rank": 2},
            {"code": "ILSD", "rank": 3},
        ],
    )
    assert [(item["code"], item["rank"]) for item in saved["wishes"]] == [
        ("Cyber", 1),
        ("NetCloud", 2),
        ("ILSD", 3),
    ]
    assert [item["name"] for item in saved["wishes"]] == [
        "Cybersécurité",
        "Networks and Cloud",
        "Ingénierie Logicielle et Systèmes Distribués",
    ]

    repeated = replace(
        client,
        [
            {"code": "Cyber", "rank": 1},
            {"code": "NetCloud", "rank": 2},
            {"code": "ILSD", "rank": 3},
        ],
    )
    assert [(item["code"], item["rank"]) for item in repeated["wishes"]] == [
        ("Cyber", 1),
        ("NetCloud", 2),
        ("ILSD", 3),
    ]
    with SessionLocal() as db:
        rows = list(
            db.scalars(
                select(TafPreference)
                .where(TafPreference.account_id == account_id)
                .order_by(TafPreference.preference_rank)
            )
        )
        assert [(row.taf_code, row.preference_rank) for row in rows] == [
            ("Cyber", 1),
            ("NetCloud", 2),
            ("ILSD", 3),
        ]

    reordered = replace(client, [{"code": "NetCloud", "rank": 1}])
    assert [(item["code"], item["rank"]) for item in reordered["wishes"]] == [("NetCloud", 1)]
    empty = replace(client, [])
    assert empty["wishes"] == []


@pytest.mark.parametrize(
    "wishes",
    [
        [{"code": "NotACanonicalTaf", "rank": 1}],
        [{"code": "NetCloud", "rank": 1}, {"code": "NetCloud", "rank": 2}],
        [{"code": "NetCloud", "rank": 1}, {"code": "Cyber", "rank": 1}],
        [{"code": "NetCloud", "rank": 2}],
        [{"code": "NetCloud", "rank": "1"}],
        [{"code": "NetCloud", "rank": 1, "label": "unsafe"}],
    ],
)
def test_taf_mutation_rejects_invalid_payloads(
    client: TestClient,
    monkeypatch,
    wishes: list[dict],
) -> None:
    active_participant(client, monkeypatch, "taf-invalid@imt-atlantique.fr")

    response = client.put(
        "/api/v1/leaderboard/taf-wishes",
        json={"wishes": wishes},
        headers=csrf_headers(client),
    )

    assert response.status_code == 422


def test_taf_mutation_requires_authenticated_ranking_owner(client: TestClient, monkeypatch) -> None:
    active_participant(client, monkeypatch, "taf-owner@imt-atlantique.fr")
    outsider = ImtJourneyClient(client.app, base_url="https://testserver")

    assert outsider.put(
        "/api/v1/leaderboard/taf-wishes",
        json={"wishes": [{"code": "NetCloud", "rank": 1}]},
        headers={"Origin": "https://testserver"},
    ).status_code in {401, 403}

    non_participant = ImtJourneyClient(client.app, base_url="https://testserver")
    prepare_owner(non_participant, "taf-nonparticipant@imt-atlantique.fr")
    blocked = non_participant.put(
        "/api/v1/leaderboard/taf-wishes",
        json={"wishes": [{"code": "NetCloud", "rank": 1}]},
        headers=csrf_headers(non_participant),
    )
    assert blocked.status_code == 409

    cross_identity = client.put(
        "/api/v1/leaderboard/taf-wishes",
        json={"account_id": "another-account", "wishes": []},
        headers=csrf_headers(client),
    )
    assert cross_identity.status_code == 422


def test_taf_trends_filter_scopes_and_participant_detail(
    client: TestClient,
    monkeypatch,
) -> None:
    alpha = active_participant(client, monkeypatch, "tafalpha@imt-atlantique.fr")
    beta = ImtJourneyClient(client.app, base_url="https://testserver")
    gamma = ImtJourneyClient(client.app, base_url="https://testserver")
    active_participant(beta, monkeypatch, "tafbeta@imt-atlantique.fr")
    active_participant(gamma, monkeypatch, "tafgamma@imt-atlantique.fr")
    replace(
        client,
        [
            {"code": "NetCloud", "rank": 1},
            {"code": "Cyber", "rank": 2},
            {"code": "ILSD", "rank": 3},
        ],
    )
    replace(beta, [{"code": "NetCloud", "rank": 1}, {"code": "ILSD", "rank": 2}])
    replace(gamma, [{"code": "Cyber", "rank": 1}, {"code": "NetCloud", "rank": 2}])

    board = client.get("/api/v1/leaderboard?taf=NetCloud&taf_scope=v1").json()["board"]
    assert board["taf_filter"] == "NetCloud"
    assert board["taf_scope"] == "v1"
    assert [entry["official_name"] for entry in board["entries"]] == [
        "Tafalpha STUDENT",
        "Tafbeta STUDENT",
    ]
    assert all(entry["taf_wishes"][0]["code"] == "NetCloud" for entry in board["entries"])

    top3 = client.get("/api/v1/leaderboard?taf=NetCloud&taf_scope=top3").json()["board"]
    assert top3["participant_count"] == 3
    any_wish = client.get("/api/v1/leaderboard?taf=NetCloud&taf_scope=any").json()["board"]
    assert any_wish["participant_count"] == 3

    trends = {item["code"]: item for item in any_wish["taf_trends"]}
    assert len(any_wish["taf_trends"]) == 10
    assert trends["NetCloud"] == {
        "code": "NetCloud",
        "name": "Networks and Cloud",
        "campus": "Rennes",
        "category": "CORE",
        "display_category": "Cœur de métier",
        "v1_count": 2,
        "top3_count": 3,
        "any_count": 3,
    }
    assert trends["Cyber"]["v1_count"] == 1
    assert trends["Cyber"]["top3_count"] == 2
    assert trends["Cyber"]["any_count"] == 2
    assert all("seat" not in key.lower() and "capacity" not in key.lower() for key in trends["NetCloud"])

    with SessionLocal() as db:
        assert db.scalar(
            select(TafPreference).where(
                TafPreference.account_id == alpha,
                TafPreference.taf_code == "NetCloud",
            )
        )


def test_failed_preference_update_rolls_back_existing_state(
    client: TestClient,
    monkeypatch,
) -> None:
    account_id = active_participant(client, monkeypatch, "taf-rollback@imt-atlantique.fr")
    replace(client, [{"code": "NetCloud", "rank": 1}, {"code": "Cyber", "rank": 2}])
    real_replace: Callable = leaderboard_router.replace_wishes

    def fail_after_delete(db, account, items):  # noqa: ANN001
        db.execute(delete(TafPreference).where(TafPreference.account_id == account.id))
        raise IntegrityError("forced test failure", {}, RuntimeError("forced"))

    monkeypatch.setattr(leaderboard_router, "replace_wishes", fail_after_delete)
    response = client.put(
        "/api/v1/leaderboard/taf-wishes",
        json={"wishes": [{"code": "ILSD", "rank": 1}]},
        headers=csrf_headers(client),
    )
    assert response.status_code == 409
    monkeypatch.setattr(leaderboard_router, "replace_wishes", real_replace)

    persisted = client.get("/api/v1/leaderboard/taf-wishes").json()["wishes"]
    assert [(item["code"], item["rank"]) for item in persisted] == [("NetCloud", 1), ("Cyber", 2)]
    with SessionLocal() as db:
        assert db.scalar(
            select(TafPreference).where(
                TafPreference.account_id == account_id,
                TafPreference.taf_code == "NetCloud",
            )
        )
