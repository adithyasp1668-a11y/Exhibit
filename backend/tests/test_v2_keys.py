"""API keys: created and revoked by people, used by connected systems."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.factory import create_app
from app.store import CaseStore
from app.tools.redact import redact_text
from app.v2 import keys

ALICE, BOB, VIC, EVE = (f"{name}-token-0123456789" for name in ("alice", "bob", "vic", "eve"))
URL = "/api/v2/keys"


@pytest.fixture
def start(monkeypatch, tmp_path):
    for name, value in {
        "EXHIBIT_V2": "1", "EXHIBIT_V2_WORKFLOWS": "", "EXHIBIT_V2_SOURCES": "", "EXHIBIT_SIMULATOR_URL": "",
        "EXHIBIT_V2_MEMBERS": "alice:acme,vic:acme,bob:globex",
        "EXHIBIT_REVIEWERS": f"alice:{ALICE},bob:{BOB},vic:{VIC},eve:{EVE}",
        "EXHIBIT_ROLES": "alice:operator,bob:operator,eve:operator,vic:viewer,vic:reviewer",
    }.items():
        monkeypatch.setenv(name, value)
    return lambda: TestClient(create_app(store=CaseStore(str(tmp_path / "keys.db"))))


@pytest.fixture
def api(start):
    return start()


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def create(api, source="production", token=ALICE, **more):
    return api.post(URL, json={"source": source, **more}, headers=bearer(token))


def listed(api, token=ALICE):
    return api.get(URL, headers=bearer(token)).json()["keys"]


def send(api, key):
    body = {"sampled_at": datetime.now(timezone.utc).isoformat(), "services": [
        {"service": "checkout", "requests_per_second": 1, "error_percent": 0, "p95_ms": 5}]}
    return api.post("/api/v2/service-snapshots", json=body, headers=bearer(key)).status_code


def later(monkeypatch, **delta):
    monkeypatch.setattr(keys, "_now", lambda: datetime.now(timezone.utc) + timedelta(**delta))


def test_a_new_key_sends_to_its_own_workspace_only(api):
    made = create(api)
    assert made.status_code == 201 and made.headers["cache-control"] == "no-store"
    assert send(api, made.json()["key"]) == 202
    seen = lambda who: [s["source"] for s in api.get("/api/v2/service-snapshots", headers=bearer(who)).json()["sources"]]
    assert seen(ALICE) == ["production"] and seen(BOB) == []


def test_the_key_is_shown_once_and_never_stored(api, tmp_path):
    key = create(api).json()["key"]
    answer = api.get(URL, headers=bearer(ALICE)).text
    assert key not in answer and "digest" not in answer
    stored = b"".join(path.read_bytes() for path in tmp_path.glob("keys.db*"))
    assert b"v2_api_keys" in stored and key.encode() not in stored
    assert key.startswith(listed(api)[0]["hint"]) and len(listed(api)[0]["hint"]) == 8


def test_a_key_in_a_log_never_reaches_the_ai_model(api):
    key = create(api).json()["key"]
    assert key not in redact_text(f"connector started with {key} for production")


def test_a_revoked_key_stops_at_once_and_stays_on_record(api, start):
    made = create(api).json()
    assert send(api, made["key"]) == 202
    revoke = lambda who: api.post(f"{URL}/{made['id']}/revoke", headers=bearer(who))
    first = revoke(ALICE).json()
    assert (first["status"], first["revoked_by"]) == ("revoked", "alice")
    assert send(api, made["key"]) == 401
    assert revoke(ALICE).json()["revoked_at"] == first["revoked_at"]
    assert send(start(), made["key"]) == 401  # still revoked after a restart


def test_keys_survive_a_restart(api, start):
    assert send(api, key := create(api).json()["key"]) == 202
    assert send(start(), key) == 202


def test_an_expired_key_stops(api, monkeypatch):
    short, forever = create(api, expires_in_days=1).json(), create(api, "crm", expires_in_days=None).json()
    assert forever["expires_at"] is None
    later(monkeypatch, hours=23)
    assert send(api, short["key"]) == 202
    later(monkeypatch, hours=25)
    assert send(api, short["key"]) == 401 and send(api, forever["key"]) == 202
    assert {key["source"]: key["status"] for key in listed(api)} == {"production": "expired", "crm": "active"}


def test_another_workspace_cannot_see_or_revoke_a_key(api):
    made = create(api).json()
    assert listed(api, BOB) == []
    assert api.post(f"{URL}/{made['id']}/revoke", headers=bearer(BOB)).status_code == 404
    assert send(api, made["key"]) == 202


def test_only_an_operator_of_a_workspace_manages_keys(api):
    made = create(api).json()
    assert len(listed(api, VIC)) == 1  # may look
    assert create(api, token=VIC).status_code == 403
    assert api.post(f"{URL}/{made['id']}/revoke", headers=bearer(VIC)).status_code == 403
    assert create(api, token=EVE).status_code == 403  # in no workspace
    assert api.get(URL).status_code == 401
    # A key sends data. It cannot read, or make more keys.
    assert api.get(URL, headers=bearer(made["key"])).status_code == 401
    assert create(api, token=made["key"]).status_code == 401
    assert api.get("/api/incidents", headers=bearer(made["key"])).status_code == 401


def test_a_replacement_works_beside_the_old_key(api):
    old, new = create(api).json(), create(api).json()
    assert send(api, old["key"]) == send(api, new["key"]) == 202
    third = create(api)
    assert third.status_code == 409 and "Revoke one first" in third.json()["detail"]
    api.post(f"{URL}/{old['id']}/revoke", headers=bearer(ALICE))
    assert send(api, new["key"]) == 202 and create(api).status_code == 201


def test_simultaneous_requests_cannot_pass_the_limit(api):
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: create(api).status_code, range(8)))
    assert sorted(codes) == [201] * 2 + [409] * 6


def test_a_workspace_has_a_limit(api, monkeypatch):
    monkeypatch.setattr(keys, "MAX_ACTIVE", 2)
    assert [create(api, name).status_code for name in ("a", "b", "c")] == [201, 201, 409]
    assert create(api, token=BOB).status_code == 201


@pytest.mark.parametrize("body", [
    {"source": ""}, {"source": "Has Spaces"}, {"source": "a" * 65}, {"source": "ok\n"}, {}, {"source": "ok", "workspace": "globex"},
    {"source": "ok", "expires_in_days": 0}, {"source": "ok", "expires_in_days": 366},
])
def test_bad_input_is_refused(api, body):
    assert api.post(URL, json=body, headers=bearer(ALICE)).status_code == 422
    assert listed(api) == []


def test_last_use_is_recorded_at_most_once_a_minute(api, monkeypatch):
    key = create(api).json()["key"]
    assert listed(api)[0]["last_used_at"] is None
    send(api, key)
    first = listed(api)[0]["last_used_at"]
    send(api, key)
    assert first and listed(api)[0]["last_used_at"] == first
    later(monkeypatch, minutes=2)
    send(api, key)
    assert listed(api)[0]["last_used_at"] > first


@pytest.mark.parametrize("token", ["exh_" + "x" * 43, "exh_", "", "é"])
def test_an_unknown_key_is_refused(api, token):
    assert api.post("/api/v2/events", json={}, headers={"Authorization": f"Bearer {token}".encode()}).status_code in (401, 422)
    assert api.app.state.v2_keys.identify(f"Bearer {token}") is None


def test_a_browser_needs_its_session_token_to_create_a_key(api, monkeypatch):
    monkeypatch.setenv("FRONTEND_ORIGIN", "http://localhost:3000")
    api.base_url = "http://localhost:3000"
    session = api.post("/api/v1/session", json={"username": "alice", "password": ALICE}).json()
    assert api.post(URL, json={"source": "production"}).status_code == 403
    assert api.post(URL, json={"source": "production"}, headers={"X-CSRF-Token": session["csrf_token"]}).status_code == 201


def test_api_key_cannot_collide_with_or_overwrite_static_source(start, monkeypatch):
    # Pre-existing key created before static source "customworks" is added.
    first = start()
    existing_key = create(first, source="customworks").json()["key"]
    assert send(first, existing_key) == 202

    static_token = "static-customworks-token-0123456789abcdef"
    monkeypatch.setenv("EXHIBIT_V2_SOURCES", f"acme/customworks@staging:{static_token}")
    second = start()

    # Creating a new key with a reserved static source name is refused with 409.
    conflict = create(second, source="customworks")
    assert conflict.status_code == 409 and "reserved" in conflict.json()["detail"].lower()

    # Different workspace is unaffected and may still use the same source label.
    assert create(second, source="customworks", token=BOB).status_code == 201

    # Pre-existing colliding key is refused at runtime (403), while static token still succeeds (202).
    assert send(second, existing_key) == 403
    assert send(second, static_token) == 202


def test_redact_text_strips_additional_secret_formats():
    pem = "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBgkqhkiG9w0BAQE\n-----END PRIVATE KEY-----"
    jwt = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U"
    gh_pat = "github_pat_" + "A1b2C3d4E5" * 3
    gh_classic = "ghp_" + "a1B2c3D4e5" * 3
    aws_key = "AKIA" + "0123456789ABCDEF"
    slack_key = "xoxb-1234567890-abcdef123456"
    for sample in (pem, jwt, gh_pat, gh_classic, aws_key, slack_key):
        redacted = redact_text(f"log line: {sample} done")
        assert sample not in redacted
        assert "[REDACTED_" in redacted
