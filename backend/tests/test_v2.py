"""V2 milestone 1. Both example workflows run through the same tests; nothing here names a step."""

from __future__ import annotations

import itertools
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect

from app.factory import create_app
from app.store import CaseStore
from app.v2.access import ConfigError, load_members, load_sources
from app.v2.contract import WorkflowError, load_workflow, load_workflows

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "v2"
WORKFLOWS = load_workflows(EXAMPLES / "workflows")
ACME, ACME_CRM, GLOBEX = "a" * 32, "c" * 32, "g" * 32
ALICE, BOB, EVE = "alice-token-0123456789", "bob-token-0123456789", "eve-token-0123456789"


@pytest.fixture(params=WORKFLOWS, ids=lambda w: w.id)
def workflow(request):
    return request.param


@pytest.fixture
def settings(monkeypatch, tmp_path):
    folder = tmp_path / "workflows"
    folder.mkdir()
    for path in (EXAMPLES / "workflows").iterdir():
        (folder / path.name).write_text(path.read_text())
    for name, value in {
        "EXHIBIT_V2": "1", "EXHIBIT_V2_WORKFLOWS": str(folder), "EXHIBIT_SIMULATOR_URL": "", "EXHIBIT_ROLES": "",
        "EXHIBIT_V2_SOURCES": f"acme/billing:{ACME},acme/crm:{ACME_CRM},globex/billing:{GLOBEX}",
        "EXHIBIT_V2_MEMBERS": "alice:acme,bob:globex",
        "EXHIBIT_REVIEWERS": f"alice:{ALICE},bob:{BOB},eve:{EVE}",
    }.items():
        monkeypatch.setenv(name, value)
    return folder


@pytest.fixture
def start(settings, tmp_path):
    return lambda: TestClient(create_app(store=CaseStore(str(tmp_path / "v2.db"))))


@pytest.fixture
def api(start):
    return start()


def event(workflow, sequence, status="succeeded", step=None, **changes):
    step = step or workflow.steps[sequence - 1]
    return {"event_id": f"evt-{sequence}", "transaction_id": "tx-1", "workflow": workflow.id,
            "workflow_version": workflow.version, "sequence": sequence, "operation": step, "status": status,
            "occurred_at": f"2026-12-29T09:{sequence:02}:00Z", "evidence_ref": f"fixture://{step}/evt-{sequence}", **changes}


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def post(api, body, token=ACME):
    return api.post("/api/v2/events", json=body, headers=bearer(token))


def read(api, workflow, transaction="tx-1", token=ALICE):
    return api.get(f"/api/v2/transactions/{workflow.id}/{transaction}", headers=bearer(token))


def after(api, workflow, *events):
    for item in events:
        assert post(api, item).status_code == 202
    return read(api, workflow).json()


def statuses(found):
    return [step["status"] for step in found["steps"]]


# --- the acceptance table in docs/EXHIBIT_V2.md ---


def test_a_rejected_step_leaves_the_payment_preserved(api, workflow):
    found = after(api, workflow, event(workflow, 1), event(workflow, 2, "rejected"))
    assert found["state"] == "incomplete" and found["failed_step"] == workflow.steps[1]
    assert statuses(found) == ["succeeded", "rejected"]
    assert [row["evidence_ref"] for row in found["timeline"]] == [f"fixture://{s}/evt-{n}" for n, s in enumerate(workflow.steps, 1)]


def test_every_step_succeeded_is_complete(api, workflow):
    assert after(api, workflow, *(event(workflow, n) for n in range(1, len(workflow.steps) + 1)))["state"] == "complete"


def test_a_timeout_is_uncertain_not_rejected(api, workflow):
    found = after(api, workflow, event(workflow, 1), event(workflow, 2, "timed_out"))
    assert (found["state"], found["failed_step"], found["recovery_available"]) == ("uncertain", None, False)


def test_a_gap_is_uncertain(api, workflow):
    found = after(api, workflow, event(workflow, 2, "rejected"))
    assert (found["state"], found["missing_sequences"], found["recovery_available"]) == ("uncertain", [1], False)
    assert statuses(found) == ["not_reported", "rejected"]


def test_silence_is_not_a_failure(api, workflow):
    found = after(api, workflow, event(workflow, 1))
    assert (found["state"], found["failed_step"]) == ("in_progress", None)


def test_arrival_order_does_not_matter(start, tmp_path, workflow):
    # The third event settles a timeout, so every arrival order passes through different states.
    events = [event(workflow, 1), event(workflow, 2, "timed_out"), event(workflow, 3, "rejected", step=workflow.steps[1])]
    answers = []
    for number, order in enumerate(itertools.permutations(events)):
        api = start()
        for item in order:
            assert post(api, {**item, "event_id": f"{item['event_id']}-{number}", "transaction_id": f"tx-{number}"}).status_code == 202
        found = read(api, workflow, f"tx-{number}").json()
        answers.append((found["state"], found["reason"], found["steps"], [row["sequence"] for row in found["timeline"]]))
    assert all(answer == answers[0] for answer in answers)
    assert answers[0][0] == "incomplete"


def test_the_same_event_twice_is_stored_once(api, workflow):
    first = event(workflow, 1)
    assert post(api, first).json() == {"event_id": "evt-1", "duplicate": False}
    # Another key order and another way to write the same moment are still the same event.
    again = dict(reversed(list({**first, "occurred_at": "2026-12-29T14:31:00+05:30"}.items())))
    assert post(api, again).json() == {"event_id": "evt-1", "duplicate": True}
    assert len(read(api, workflow).json()["timeline"]) == 1


def test_simultaneous_copies_are_stored_once(api, workflow):
    with ThreadPoolExecutor(8) as pool:
        answers = list(pool.map(lambda _: post(api, event(workflow, 1)), range(8)))
    assert [a.status_code for a in answers] == [202] * 8
    assert sum(not a.json()["duplicate"] for a in answers) == 1


def test_changed_content_is_refused_and_the_original_kept(api, workflow):
    before = after(api, workflow, event(workflow, 1), event(workflow, 2, "rejected"))
    refused = post(api, event(workflow, 2, "succeeded"))
    assert refused.status_code == 409 and refused.json()["code"] == "conflict"
    found = read(api, workflow).json()
    assert found["timeline"] == before["timeline"]
    assert found["state"] == "uncertain" and len(found["conflicts"]) == 1
    post(api, event(workflow, 2, "succeeded"))
    assert len(read(api, workflow).json()["conflicts"]) == 1


def test_a_second_event_for_one_sequence_is_refused(api, workflow):
    after(api, workflow, event(workflow, 1))
    assert post(api, event(workflow, 1, "rejected", event_id="other")).status_code == 409
    assert read(api, workflow).json()["state"] == "uncertain"


def test_an_event_id_reused_for_another_transaction_flags_both(api, workflow):
    after(api, workflow, event(workflow, 1))
    assert post(api, event(workflow, 1, event_id="evt-9", transaction_id="tx-2")).status_code == 202
    assert post(api, event(workflow, 2, event_id="evt-1", transaction_id="tx-2")).status_code == 409
    assert [read(api, workflow, tx).json()["state"] for tx in ("tx-1", "tx-2")] == ["uncertain"] * 2


def test_workspaces_with_the_same_ids_stay_apart(api, workflow):
    after(api, workflow, event(workflow, 1), event(workflow, 2, "rejected"))
    assert read(api, workflow, token=BOB).status_code == 404
    assert api.get("/api/v2/transactions", headers=bearer(BOB)).json()["items"] == []
    assert post(api, event(workflow, 1), GLOBEX).json()["duplicate"] is False
    assert post(api, event(workflow, 2), GLOBEX).status_code == 202
    assert read(api, workflow, token=BOB).json()["state"] == "complete"
    assert read(api, workflow).json()["state"] == "incomplete"


def test_two_sources_of_one_workspace_may_use_the_same_event_id(api, workflow):
    assert post(api, event(workflow, 1)).status_code == 202
    assert post(api, event(workflow, 2, event_id="evt-1"), ACME_CRM).status_code == 202
    assert [row["source"] for row in read(api, workflow).json()["timeline"]] == ["billing", "crm"]


def test_a_new_version_leaves_existing_transactions_alone(api, start, settings, workflow):
    before = after(api, workflow, *(event(workflow, n) for n in (1, 2)))
    (settings / "next.yaml").write_text(json.dumps(
        {"id": workflow.id, "version": 2, "steps": [*workflow.steps, "receipt"]}))
    api = start()
    assert read(api, workflow).json() == before
    newer = workflow.model_copy(update={"version": 2, "steps": [*workflow.steps, "receipt"]})
    assert post(api, event(newer, 3)).status_code == 409  # tx-1 belongs to version 1
    for n in (1, 2):
        assert post(api, event(newer, n, transaction_id="tx-2", event_id=f"new-{n}")).status_code == 202
    assert read(api, workflow, "tx-2").json()["state"] == "in_progress"


def test_switched_off_adds_no_route_and_no_table(settings, monkeypatch, tmp_path):
    monkeypatch.setenv("EXHIBIT_V2", "")
    monkeypatch.setenv("EXHIBIT_V2_SOURCES", "nonsense")  # not even read
    store = CaseStore(str(tmp_path / "v1.db"))
    api = TestClient(create_app(store=store))
    assert post(api, event(WORKFLOWS[0], 1)).status_code == 404
    assert api.get("/api/v2/transactions", headers=bearer(ALICE)).status_code == 404
    assert not [name for name in inspect(store.engine).get_table_names() if name.startswith("v2_")]


# --- contradictions, access and the contract ---


@pytest.mark.parametrize("second", ["succeeded", "rejected", "timed_out"])
def test_a_second_report_after_a_definitive_one_needs_a_person(api, workflow, second):
    found = after(api, workflow, event(workflow, 1), event(workflow, 2, second, step=workflow.steps[0]))
    assert found["state"] == "uncertain" and statuses(found)[0] == "conflicting"


def test_a_step_without_the_one_before_it_needs_a_person(api, workflow):
    assert after(api, workflow, event(workflow, 1, step=workflow.steps[1]))["state"] == "uncertain"


def test_a_step_after_a_rejection_needs_a_person(api, workflow):
    found = after(api, workflow, event(workflow, 1, "rejected"), event(workflow, 2))
    assert found["state"] == "uncertain"


@pytest.mark.parametrize("token", ["", "wrong", ALICE])
def test_only_an_integration_credential_can_send(api, workflow, token):
    assert post(api, event(workflow, 1), token).status_code == 401


@pytest.mark.parametrize("token,status", [("", 401), (ACME, 401), (EVE, 403)])
def test_only_a_member_can_read(api, workflow, token, status):
    after(api, workflow, event(workflow, 1))
    assert read(api, workflow, token=token).status_code == status
    assert api.get("/api/v2/transactions", headers=bearer(token)).status_code == status


def test_the_workspace_cannot_be_chosen_by_the_caller(api, workflow):
    assert post(api, event(workflow, 1, workspace="globex")).status_code == 422
    after(api, workflow, event(workflow, 1))
    found = api.get("/api/v2/transactions?workspace=acme", headers={**bearer(BOB), "X-Workspace": "acme"}).json()
    assert (found["workspace"], found["total"]) == ("globex", 0)


@pytest.mark.parametrize("change", [
    {"workflow": "unknown"}, {"workflow_version": 9}, {"operation": "refund"}, {"status": "failed"}, {"sequence": 0},
    {"sequence": "1"}, {"sequence": True}, {"sequence": 10**9}, {"occurred_at": "2026-12-29T09:00:00"},
    {"occurred_at": 1}, {"transaction_id": "jane@example.com"}, {"evidence_ref": "https://host/x?token=secret"},
    {"evidence_ref": "javascript:alert(1)"}, {"card_number": "4242424242424242"},
])
def test_an_event_outside_the_contract_is_refused_without_repeating_it(api, workflow, change):
    refused = post(api, {**event(workflow, 1), **change})
    assert refused.status_code == 422
    assert not any(secret in refused.text for secret in ("4242", "jane", "token=secret"))
    assert read(api, workflow).status_code == 404


def test_the_list_is_paged(api, workflow):
    for n in range(3):
        post(api, event(workflow, 1, event_id=f"e{n}", transaction_id=f"tx-{n}"))
    page = api.get("/api/v2/transactions?limit=2&offset=2", headers=bearer(ALICE)).json()
    assert page["total"] == 3 and [row["transaction_id"] for row in page["items"]] == ["tx-0"]


@pytest.mark.parametrize("text", [
    "id: a\nversion: 1\nsteps: [pay, pay]", "id: a\nversion: 0\nsteps: [pay]", "id: a\nversion: 1\nsteps: []",
    "id: a\nsteps: [pay]", "id: a\nversion: 1\nsteps: [pay]\nretry: true", "steps: [", "",
])
def test_a_bad_workflow_file_is_refused(tmp_path, text):
    path = tmp_path / "bad.yaml"
    path.write_text(text)
    with pytest.raises(WorkflowError, match="bad.yaml"):
        load_workflow(path)


def test_a_published_version_cannot_change(api, start, settings):
    (settings / "checkout.yaml").write_text("id: checkout\nversion: 1\nsteps: [payment]\n")
    with pytest.raises(WorkflowError, match="Raise its version"):
        start()


def test_bad_access_settings_are_refused_without_showing_a_token():
    for value in ("acme:" + ACME, "acme/billing:short", f"acme/a:{ACME},acme/b:{ACME}"):
        with pytest.raises(ConfigError) as refused:
            load_sources({"EXHIBIT_V2_SOURCES": value})
        assert ACME not in str(refused.value) and "short" not in str(refused.value)
    with pytest.raises(ConfigError):
        load_sources({"EXHIBIT_V2_SOURCES": f"acme/a:{ACME}", "EVENT_TOKEN": ACME})
    with pytest.raises(ConfigError):
        load_members({"EXHIBIT_V2_MEMBERS": "alice:acme,alice:globex"})


@pytest.mark.parametrize("members,shared,expected", [
    ("", "", {"alice": "default", "bob": "default", "eve": "default"}),
    ("", "acme", {"alice": "acme", "bob": "acme", "eve": "acme"}),
    ("alice:acme", "globex", {"alice": "acme"}),
])
def test_reviewers_share_a_workspace_only_without_a_member_list(settings, monkeypatch, members, shared, expected):
    monkeypatch.setenv("EXHIBIT_V2_MEMBERS", members)
    monkeypatch.setenv("EXHIBIT_WORKSPACE", shared)
    assert load_members() == expected


def test_the_shared_workspace_needs_reviewers_and_a_valid_name():
    assert load_members({"EXHIBIT_WORKSPACE": "acme"}) == {}
    with pytest.raises(ConfigError, match="EXHIBIT_WORKSPACE"):
        load_members({"EXHIBIT_REVIEWERS": f"alice:{ALICE}", "EXHIBIT_WORKSPACE": "Acme Inc"})


def test_a_shared_workspace_shows_its_own_transactions_only(start, monkeypatch):
    workflow = WORKFLOWS[0]
    monkeypatch.setenv("EXHIBIT_V2_MEMBERS", "")
    monkeypatch.setenv("EXHIBIT_WORKSPACE", "acme")
    api = start()
    assert post(api, event(workflow, 1)).status_code == 202
    assert post(api, event(workflow, 1, transaction_id="tx-2"), GLOBEX).status_code == 202
    for token in (ALICE, BOB, EVE):
        assert read(api, workflow, token=token).status_code == 200
        assert read(api, workflow, "tx-2", token).status_code == 404
    assert read(api, workflow, token="nobody-token-0123456789").status_code == 401


def test_the_replay_command_shows_both_incomplete_transactions():
    done = subprocess.run([sys.executable, str(EXAMPLES / "replay.py")], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr
    assert "checkout v1 / order-201: INCOMPLETE" in done.stdout
    assert "subscription v1 / sub-104: INCOMPLETE" in done.stdout
    assert done.stdout.count("duplicate") == 4


def test_connector_workspace_and_freshness(api):
    from datetime import datetime, timedelta, timezone
    import httpx
    from integration.prometheus_connector import send

    def prom(request):
        query = request.url.params["query"]
        value = "42" if "histogram_quantile" in query else "2" if "status_code" in query else "8"
        return httpx.Response(200, json={"status": "success", "data": {"result": [{"value": [0, value]}]}})

    def intake(request):
        assert request.headers["Authorization"] == f"Bearer {ACME}"
        result = api.post(request.url.path, json=json.loads(request.content), headers=bearer(ACME))
        return httpx.Response(result.status_code, json=result.json())

    with httpx.Client(base_url="http://prom", transport=httpx.MockTransport(prom)) as source, \
            httpx.Client(base_url="https://exhibit", transport=httpx.MockTransport(intake),
                         headers=bearer(ACME)) as destination:
        send(source, destination, ["playback"])

    url = "/api/v2/service-snapshots"
    report = api.get(url, headers=bearer(ALICE)).json()["sources"][0]
    assert report["services"][0]["p95_ms"] == 42
    assert not report["stale"]
    assert api.get(url, headers=bearer(BOB)).json()["sources"] == []
    assert api.get(url, headers=bearer(ACME)).status_code == 401
    old = {"sampled_at": (datetime.now(timezone.utc) - timedelta(minutes=3)).isoformat(),
           "services": report["services"]}
    assert not api.post(url, json=old, headers=bearer(ACME)).json()["stored"]
    assert api.post(url, json=old, headers=bearer(GLOBEX)).json()["stored"]
    assert api.get(url, headers=bearer(BOB)).json()["sources"][0]["stale"]
    assert api.post(url, json={**old, "workspace": "acme"}, headers=bearer(GLOBEX)).status_code == 422


@pytest.mark.parametrize("status,rows,expected", [
    (503, [], {"unavailable": True}),
    (200, [], {}),
    (200, [{"value": [0, "0"]}], {"requests_per_second": 0.0}),
])
def test_connector_distinguishes_errors_from_no_traffic(status, rows, expected):
    import httpx
    from integration.prometheus_connector import sample

    def handler(request):
        return httpx.Response(status, json={"status": "success", "data": {"result": rows}})

    with httpx.Client(base_url="http://prom", transport=httpx.MockTransport(handler)) as source:
        result = sample(source, "identity", "2026-12-29T09:00:00Z")
    assert result == {"service": "identity", "requests_per_second": None,
                      "error_percent": None, "p95_ms": None, **expected}


def test_github_service_map_uses_workspace_allowlist(api, monkeypatch):
    from app.v2 import github_map

    monkeypatch.setenv("EXHIBIT_V2_GITHUB_REPOS", "acme:team/shop,globex:team/other")
    monkeypatch.setattr(github_map, "scan", lambda repos: {"repositories": repos})
    url = "/api/v2/github/service-map"
    assert api.post(url, headers=bearer(ACME)).status_code == 401
    assert api.post(url, headers=bearer(ALICE)).json() == {"repositories": ["team/shop"]}
    assert api.post(url, headers=bearer(BOB)).json() == {"repositories": ["team/other"]}


def test_github_discovers_shared_backend_and_downstream_services():
    from pathlib import PurePosixPath
    from app.v2.github_map import discover

    files = {
        "storefront/vercel.json": '{"rewrites":[{"destination":"https://shop-api.onrender.com/api"}]}',
        "admin/vercel.json": "{}",
        "admin/page.tsx": 'const url = "https://shop-api.onrender.com/api";',
        "render.yaml": '''
services:
  - name: shop-api
    rootDir: api
    envVars:
      - fromDatabase: {name: db, property: connectionString}
      - fromService: {name: inventory, type: web}
  - name: inventory
    rootDir: inventory
''',
        "api/index.ts": 'import Razorpay from "razorpay"; import { initializeApp } from "firebase-admin/app";',
        "inventory/index.ts": 'import Redis from "ioredis";',
    }
    rows = discover([("team/shop", "a" * 40, {PurePosixPath(k): v for k, v in files.items()})])
    by_label = {row["label"]: row for row in rows}
    assert by_label["storefront"]["calls"] == by_label["admin"]["calls"] == [by_label["shop-api"]["id"]]
    assert set(by_label["shop-api"]["calls"]) == {by_label[n]["id"] for n in ("Razorpay", "Firebase", "db", "inventory")}
    assert by_label["inventory"]["calls"] == [by_label["Redis"]["id"]]
    assert by_label["storefront"]["provider"] == "Vercel"
    assert by_label["shop-api"]["revision"] == "a" * 40


def test_github_snapshot_reads_commit_tree_and_selected_blobs():
    import base64
    from time import monotonic
    import httpx
    from app.v2.github_map import snapshot

    revision, tree, blob = "a" * 40, "b" * 40, "c" * 40
    paths = []

    def github(req):
        path = req.url.path
        paths.append(path)
        if path.endswith("/commits"):
            return httpx.Response(200, json=[{"sha": revision, "commit": {"tree": {"sha": tree}}}])
        if path.endswith(tree):
            return httpx.Response(200, json={"tree": [
                {"path": "vercel.json", "sha": blob, "mode": "100644", "size": 2},
                {"path": ".env", "sha": "d" * 40, "mode": "100644", "size": 10},
                {"path": "link.ts", "sha": "e" * 40, "mode": "120000", "size": 10},
            ]})
        assert path.endswith(blob)
        return httpx.Response(200, json={"content": base64.b64encode(b"{}").decode()})

    with httpx.Client(base_url="https://api.github.com", transport=httpx.MockTransport(github)) as client:
        actual, files, partial = snapshot(client, "team/shop", monotonic() + 5)
    assert actual == revision and list(map(str, files)) == ["vercel.json"] and not partial
    assert len(paths) == 3


def test_github_app_session_binding_and_scoped_scan(api, monkeypatch):
    from urllib.parse import parse_qs, urlsplit
    import httpx
    from app.v2 import github_app, github_map

    monkeypatch.setenv("EXHIBIT_GITHUB_APP_SLUG", "exhibit-test")
    monkeypatch.setenv("EXHIBIT_GITHUB_CLIENT_ID", "client-id")
    monkeypatch.setenv("EXHIBIT_GITHUB_CLIENT_SECRET", "fixture-secret")
    monkeypatch.setenv("EXHIBIT_GITHUB_PRIVATE_KEY_FILE", "fixture.pem")
    monkeypatch.setattr(github_app, "app_jwt", lambda config: "fixture-app-jwt")
    base = "/api/v2/github"
    upstream_calls = []
    repo = {"id": 10, "full_name": "team/storefront"}

    def github(req):
        upstream_calls.append(req.url.path)
        if req.url.path == "/login/oauth/access_token":
            args = parse_qs(req.content.decode())
            assert args["code_verifier"][0]
            return httpx.Response(200, json={"access_token": "fixture-user-token"})
        if req.url.path == "/user/installations/42/repositories":
            assert req.headers["Authorization"] == "Bearer fixture-user-token"
            return httpx.Response(200, json={"total_count": 1, "repositories": [repo]})
        if req.url.path == "/app/installations/42/access_tokens":
            assert req.headers["Authorization"] == "Bearer fixture-app-jwt"
            assert json.loads(req.content) == {"repository_ids": [10], "permissions": {"contents": "read"}}
            return httpx.Response(201, json={"token": "fixture-installation-token"})
        assert req.url.path == "/installation/repositories"
        return httpx.Response(200, json={"repositories": [repo, {"id": 11, "full_name": "team/unselected"}]})

    original_client = httpx.Client
    transport = httpx.MockTransport(github)
    monkeypatch.setattr(github_app, "api_client", lambda: original_client(
        base_url="https://api.github.com", transport=transport))
    monkeypatch.setattr(github_app.httpx, "Client", lambda **kw: original_client(transport=transport, **kw))
    monkeypatch.setattr(github_map, "scan", lambda repos, *, token: (
        {"repositories": repos} if token == "fixture-installation-token" else {}))

    assert api.post(base + "/authorize", headers=bearer(ALICE),
                    json={"installation_id": "42"}).status_code == 401
    login = api.post("/api/v1/session", json={"username": "alice", "password": ALICE})
    assert login.status_code == 200
    headers = {"X-CSRF-Token": login.json()["csrf_token"]}
    start = api.post(base + "/authorize", headers=headers, json={"installation_id": "42"})
    state = parse_qs(urlsplit(start.json()["url"]).query)["state"][0]
    assert api.post(base + "/complete", headers=headers, json={"state": "x" * 43, "code": "code"}).status_code == 409
    assert upstream_calls == []
    body = {"state": state, "code": "code"}
    assert api.post(base + "/complete", headers=headers, json=body).json()["repositories"] == ["team/storefront"]
    assert api.post(base + "/complete", headers=headers, json=body).status_code == 409
    assert api.post(base + "/service-map", headers=headers).json() == {"repositories": ["team/storefront"]}
    assert api.delete(base + "/connection", headers=headers).status_code == 204
    assert api.get(base + "/connection").json()["repositories"] == []


def test_repository_names_stay_in_the_workspace_that_owns_them(start, monkeypatch):
    monkeypatch.setenv("EXHIBIT_SOURCE_REPOS", "shop=acme/private-shop")
    monkeypatch.setenv("EXHIBIT_WORKSPACE", "acme")
    api = start()
    assert api.get("/api/config", headers=bearer(ALICE)).json()["repositories"] == {"shop": "acme/private-shop"}
    assert api.get("/api/config", headers=bearer(BOB)).json()["repositories"] == {}
