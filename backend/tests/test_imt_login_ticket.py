from app.main import app
from fastapi.testclient import TestClient


def test_missing_ticket_key_fails_closed(client, monkeypatch):
    monkeypatch.setitem(app.state._state, "imt_login_public_key", None)
    result = client.post(
        "/api/v1/auth/login/imt",
        json={"username": "student@example.test", "password": "synthetic-password"},
    )
    assert result.status_code == 503
    assert result.json()["detail"]["code"] == "IMT_LOGIN_KEY_UNAVAILABLE"
    assert "set-cookie" not in result.headers


def test_unknown_ticket_cannot_open_session():
    with TestClient(app, base_url="https://testserver") as browser:
        result = browser.post("/api/v1/auth/login/imt/result", json={"ticket": "a" * 43})
        assert result.status_code == 404
        assert "set-cookie" not in result.headers
