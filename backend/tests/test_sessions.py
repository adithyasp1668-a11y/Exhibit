import pytest
from fastapi.testclient import TestClient

from app import sessions
from app.factory import create_app
from app.store import CaseStore

URL = "/api/v1/session"
LOGIN = {"username": "alice", "password": "alice-token-0123456789"}
ALERT = {"alert_name": "Latency", "service": "frontend"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "alice:alice-token-0123456789,bob:bob-token-0123456789")
    monkeypatch.setenv("EXHIBIT_ROLES", "alice:operator,bob:viewer")
    monkeypatch.setenv("FRONTEND_ORIGIN", "https://exhibit.example")
    monkeypatch.setenv("EXHIBIT_SIMULATOR_URL", "")
    app = create_app(store=CaseStore(str(tmp_path / "session.db")))
    return TestClient(app, base_url="https://exhibit.example")


def test_session_lifecycle(client):
    assert client.get(URL).status_code == 401
    assert client.get("/api/incidents").status_code == 401
    assert client.get("/api/v1/services").status_code == 401
    assert client.post(URL, json={**LOGIN, "username": "bob"}).status_code == 401
    assert client.post(URL, json=LOGIN, headers={"Origin": "https://other.example"}).status_code == 403
    login = client.post(URL, json=LOGIN)
    assert login.status_code == 200
    cookie = login.headers["set-cookie"].lower()
    assert all(flag in cookie for flag in ("httponly", "secure", "samesite=strict", "path=/api"))
    assert login.headers["cache-control"] == "no-store"
    assert client.get(URL).json() == login.json()
    assert login.json()["roles"] == ["operator"]
    assert client.get("/api/me").json() == {"reviewer": "alice"}
    csrf = {"X-CSRF-Token": login.json()["csrf_token"]}
    assert client.post("/api/alerts", json=ALERT).status_code == 403
    assert client.post("/api/alerts", json=ALERT, headers={**csrf, "Origin": "https://evil.example"}).status_code == 403
    assert client.post("/api/alerts", json=ALERT, headers=csrf).json()["submitted_by"] == "alice"
    assert client.delete(URL).status_code == 403
    old = client.cookies.get(sessions.COOKIE)
    assert client.delete(URL, headers=csrf).status_code == 204
    client.cookies.set(sessions.COOKIE, old, path="/api")
    assert client.get(URL).status_code == 401


def test_rotation_and_role_checks(client, monkeypatch):
    first = client.post(URL, json=LOGIN).json()
    old = client.cookies.get(sessions.COOKIE)
    second = client.post(URL, json={"username": "bob", "password": "bob-token-0123456789"}).json()
    assert client.app.state.sessions.get(old) is None
    assert client.get("/api/v1/orders").status_code == 200
    assert client.post("/api/alerts", json=ALERT, headers={"X-CSRF-Token": first["csrf_token"]}).status_code == 403
    headers = {"X-CSRF-Token": second["csrf_token"], "Authorization": "Bearer " + LOGIN["password"]}
    assert client.post("/api/alerts", json=ALERT, headers=headers).status_code == 403
    monkeypatch.setenv("EXHIBIT_ROLES", "bob:reviewer")
    assert client.post("/api/incidents/missing/review", json={"decision": "accept", "reason": "ok"},
                       headers=headers).status_code == 404
    assert client.post("/api/incidents/missing/actions/ACT-1/approve", headers=headers).status_code == 403
    monkeypatch.setenv("EXHIBIT_REVIEWERS", "")
    assert client.get(URL).status_code == 401


def test_expired_session(client, monkeypatch):
    monkeypatch.setattr(sessions, "LIFETIME", 0)
    login = client.post(URL, json=LOGIN)
    key = login.headers["set-cookie"].split(";", 1)[0]
    assert client.get(URL, headers={"Cookie": key}).status_code == 401
