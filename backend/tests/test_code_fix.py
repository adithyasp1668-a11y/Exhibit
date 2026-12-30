"""A code fix goes dry run, second person, pull request, merge, new check. Each step refuses to be skipped."""
import base64
import json

import httpx
import pytest
from app.cases import CaseError, CaseService, Conflict, Forbidden, Unavailable
from app.code_fix import CodeFixes
from app.schemas import AlertIn, Cause, Claim, CodeFixIn, ReviewEntry, ToolLogEntry
from app.recovery_api import _incidents
from app.store import CaseStore

HEAD, MERGE, COMMIT, BLOB, NEWER = "a" * 40, "b" * 40, "c" * 40, "d" * 40, "e" * 40
PATH = "backend/orders.js"
OLD, NEW = "const key = hash(headerKey);", "const key = hash(headerKey, cart);"
TEXT = f"// orders\n{OLD}\ncreate(key);\n"


class Hub:
    """GitHub and the shop, with every write recorded."""

    def __init__(self):
        self.text, self.blob, self.writes = TEXT, BLOB, []
        self.pull = {"merged": False, "state": "open", "head": {"sha": COMMIT}, "merge_commit_sha": None}
        self.runs, self.health, self.relation, self.fail = [], {"commit": MERGE}, "behind", None

    def client(self):
        return httpx.Client(transport=httpx.MockTransport(self.answer))

    def answer(self, request):
        path = request.url.path.replace("/repos/acme/shop", "", 1)
        if request.url.host == "shop.example.com":
            return httpx.Response(200 if self.health is not None else 503, json=self.health or {})
        if request.method != "GET":
            body = json.loads(request.content)
            self.writes.append((request.method, path, body))
            if self.fail == path:
                return httpx.Response(422, json={})
            if path == "/pulls":
                return httpx.Response(201, json={"number": 7})
            return httpx.Response(201, json={"commit": {"sha": COMMIT}})
        if path == "":
            return httpx.Response(200, json={"default_branch": "main"})
        if path.startswith("/contents/"):
            return httpx.Response(200, json={"type": "file", "size": len(self.text), "encoding": "base64", "sha": self.blob,
                                             "content": base64.b64encode(self.text.encode()).decode()})
        if path.endswith("/check-runs"):
            return httpx.Response(200, json={"check_runs": self.runs})
        if path.startswith("/compare/"):
            return httpx.Response(200, json={"status": self.relation})
        if path == "/pulls/7":
            return httpx.Response(200, json=self.pull)
        return httpx.Response(200, json={"sha": HEAD})


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("EXHIBIT_SOURCE_REPOS", "shop=acme/shop")
    monkeypatch.setenv("EXHIBIT_SERVICE_HEALTH", "shop=https://shop.example.com/health")
    monkeypatch.setenv("EXHIBIT_GITHUB_WRITE_TOKEN", "test-only")
    store = CaseStore(str(tmp_path / "cases.db"))
    cases = CaseService(store)
    inc = cases.create_incident(AlertIn(alert_name="Wrong order", service="shop", summary="The cart changed"))
    store.save_exhibit("CODE-1", inc.id, {"id": "CODE-1", "type": "code", "repository": "acme/shop", "snippets": [{"path": PATH}]})
    with store.unit() as unit:
        inc = unit.get_incident(inc.id)
        inc.status, inc.submitted_by = "confirmed", "reporter"
        inc.causes = [Cause(rank=1, service="shop", cause_type="code_defect", summary="The key ignores the cart",
                            confidence=0.9, claims=[Claim(text="Key uses only the header", status="supported", exhibits=["CODE-1"])])]
        inc.tool_log.append(ToolLogEntry(step=1, tool="get_source_code", args={}, summary="", exhibits=["CODE-1"], duration_ms=1))
        unit.save_incident(inc)
    hub = Hub()
    return hub, CodeFixes(cases, hub.client), inc.id, store


def change(**more):
    return CodeFixIn(**{"path": PATH, "before": OLD, "after": NEW, "reason": "The key ignored the cart", **more})


def opened(world):
    _, fixes, inc, _ = world
    fix = fixes.dry_run(inc, change(), "writer")
    return fixes.approve(inc, fix.id, "approver")


def test_a_dry_run_shows_the_change_and_writes_nothing(world):
    hub, fixes, inc, _ = world
    fix = fixes.dry_run(inc, change(), "writer")
    assert fix.status == "checked" and f"-{OLD}" in fix.diff and f"+{NEW}" in fix.diff and hub.writes == []


@pytest.mark.parametrize("bad", [
    {"path": "backend/other.js"}, {"before": "const missing = 1;"}, {"after": OLD}, {"after": "const password = 'hunter2hunter2';"},
])
def test_a_change_that_cannot_be_trusted_is_refused(world, bad):
    hub, fixes, inc, _ = world
    with pytest.raises(CaseError):
        fixes.dry_run(inc, change(**bad), "writer")
    assert hub.writes == []


def test_a_repeated_passage_is_refused(world):
    hub, fixes, inc, _ = world
    hub.text = TEXT * 2
    with pytest.raises(CaseError, match="2 times"):
        fixes.dry_run(inc, change(), "writer")


def test_an_unconfirmed_cause_cannot_change_code(world):
    _, fixes, inc, store = world
    with store.unit() as unit:
        case = unit.get_incident(inc)
        case.status = "diagnosed"
        unit.save_incident(case)
    with pytest.raises(Conflict, match="Accept the cause"):
        fixes.dry_run(inc, change(), "writer")


def test_diagnosis_losing_its_citation_blocks_dry_run_and_approval(world):
    hub, fixes, inc, store = world
    fix = fixes.dry_run(inc, change(), "writer")
    with store.unit() as unit:
        case = unit.get_incident(inc)
        case.causes[0].claims[0].exhibits = []
        unit.save_incident(case)
    with pytest.raises(Conflict, match="cited diagnosis"):
        fixes.dry_run(inc, change(), "writer")
    with pytest.raises(Conflict, match="cited diagnosis"):
        fixes.approve(inc, fix.id, "approver")
    assert not hub.writes


def test_only_another_person_can_approve_and_nothing_is_merged(world):
    hub, fixes, inc, _ = world
    fix = fixes.dry_run(inc, change(), "writer")
    for person in ("writer", "reporter"):
        with pytest.raises(Forbidden):
            fixes.approve(inc, fix.id, person)
    assert hub.writes == []
    done = fixes.approve(inc, fix.id, "approver")
    assert done.status == "open" and done.pull_url == "https://github.com/acme/shop/pull/7"
    assert [(m, p) for m, p, _ in hub.writes] == [("POST", "/git/refs"), ("PUT", f"/contents/{PATH}"), ("POST", "/pulls")]
    assert base64.b64decode(hub.writes[1][2]["content"]).decode() == TEXT.replace(OLD, NEW)
    assert hub.writes[1][2]["branch"].startswith("exhibit/")
    with pytest.raises(Conflict):
        fixes.approve(inc, fix.id, "approver")


def test_a_block_ends_it(world):
    hub, fixes, inc, _ = world
    fix = fixes.dry_run(inc, change(), "writer")
    assert fixes.block(inc, fix.id, "approver", "Too risky").status == "blocked"
    with pytest.raises(Conflict):
        fixes.approve(inc, fix.id, "approver")
    assert hub.writes == []


def test_a_file_that_moved_on_or_a_missing_token_stops_the_approval(world, monkeypatch):
    hub, fixes, inc, store = world
    fix = fixes.dry_run(inc, change(), "writer")
    monkeypatch.delenv("EXHIBIT_GITHUB_WRITE_TOKEN")
    with pytest.raises(Unavailable, match="EXHIBIT_GITHUB_WRITE_TOKEN"):
        fixes.approve(inc, fix.id, "approver")
    assert store.get_incident(inc).code_fix.status == "checked"
    monkeypatch.setenv("EXHIBIT_GITHUB_WRITE_TOKEN", "test-only")
    hub.blob = NEWER
    with pytest.raises(Conflict, match="changed after"):
        fixes.approve(inc, fix.id, "approver")
    assert hub.writes == [] and store.get_incident(inc).code_fix.status == "failed"


def test_a_half_finished_publish_is_recorded(world):
    hub, fixes, inc, store = world
    hub.fail = "/pulls"
    fix = fixes.dry_run(inc, change(), "writer")
    with pytest.raises(Unavailable):
        fixes.approve(inc, fix.id, "approver")
    saved = store.get_incident(inc).code_fix
    assert saved.status == "failed" and saved.branch in saved.note


@pytest.mark.parametrize("runs, tests", [
    ([], "none"), ([{"status": "completed", "conclusion": "success"}], "passed"),
    ([{"status": "in_progress", "conclusion": None}], "running"),
    ([{"status": "completed", "conclusion": "failure"}, {"status": "in_progress", "conclusion": None}], "failed"),
])
def test_the_tests_of_the_pull_request_are_read(world, runs, tests):
    hub, fixes, inc, _ = world
    fix = opened(world)
    hub.runs = runs
    assert fixes.check(inc, fix.id, "writer").tests == tests


def test_a_pull_request_changed_after_the_approval_is_dropped(world):
    hub, fixes, inc, _ = world
    fix = opened(world)
    hub.pull["head"]["sha"] = NEWER
    assert fixes.check(inc, fix.id, "writer").status == "closed"


def merge(hub):
    hub.pull.update(merged=True, state="closed", merge_commit_sha=MERGE)
    hub.text = TEXT.replace(OLD, NEW)


def test_after_the_deployment_the_running_version_is_read_again(world):
    hub, fixes, inc, _ = world
    fix = opened(world)
    merge(hub)
    hub.health = {"commit": HEAD}  # the shop still runs the old version
    first = fixes.check(inc, fix.id, "writer")
    assert first.status == "merged" and first.check.code_changed and first.check.deployed is False
    with pytest.raises(Conflict):
        fixes.settle(inc, fix.id, "writer", True, "Looks fine")
    hub.health = {"commit": MERGE}
    assert fixes.check(inc, fix.id, "writer").check.deployed is True
    assert fixes.settle(inc, fix.id, "writer", True, "Ordered 100 after 10").status == "working"
    with fixes.store.engine.connect() as db:
        row = next(row for row, _ in _incidents(db) if row["incident_id"] == inc)
    assert row["service_restored_source"] == "reviewer"
    assert [e.text for e in fixes.store.get_incident(inc).timeline][-3:] == [
        f"Dry run of a change to {PATH} by writer", "Code fix approved by approver, pull request 7 opened",
        "writer checked the deployed code fix: it works"]


def test_a_version_the_service_does_not_report_stays_unknown(world):
    hub, fixes, inc, _ = world
    fix = opened(world)
    merge(hub)
    hub.health = {"status": "ok"}
    found = fixes.check(inc, fix.id, "writer").check
    assert found.answers is True and found.deployed is None and found.running_revision is None


def test_a_service_that_is_down_is_not_working(world):
    hub, fixes, inc, _ = world
    fix = opened(world)
    merge(hub)
    hub.health = None
    assert fixes.check(inc, fix.id, "writer").check.answers is False
    with pytest.raises(Conflict):
        fixes.settle(inc, fix.id, "writer", True, "Looks fine")
    assert fixes.settle(inc, fix.id, "writer", False, "It is down").status == "not_working"


SECRET = "const password = 'hunter2hunter2';"


@pytest.mark.parametrize("text", [f"{SECRET}\n{OLD}\n", f"{SECRET}\n{OLD}"])
def test_an_approver_sees_every_new_line(world, text):
    """An old secret in the passage must not excuse a new line that redaction hides."""
    hub, fixes, inc, _ = world
    hub.text = text
    passage = {"before": f"{SECRET}\n{OLD}"}
    for hidden in ("const token = steal(cart);", "const token =\nsteal(cart);"):
        with pytest.raises(CaseError, match="could not read"):
            fixes.dry_run(inc, change(**passage, after=f"{SECRET}\n{OLD}\n{hidden}"), "writer")
    fix = fixes.dry_run(inc, change(**passage, after=f"{SECRET}\n{NEW}"), "writer")
    assert f"+{NEW}" in fix.diff.split("\n") and "hunter2" not in fix.diff


def test_the_unredacted_passages_stay_in_the_store(world):
    hub, fixes, inc, store = world
    hub.text = f"{SECRET}\n{OLD}\n"
    fix = fixes.dry_run(inc, change(before=f"{SECRET}\n{OLD}", after=f"{SECRET}\n{NEW}"), "writer")
    kept = store.get_incident(inc)
    assert SECRET in kept.code_fix.before
    for answer in (fix.model_dump_json(), kept.model_dump_json(), str(kept.model_dump())):
        assert "hunter2" not in answer
    assert fixes.approve(inc, fix.id, "approver").status == "open"
    assert base64.b64decode(hub.writes[1][2]["content"]).decode() == f"{SECRET}\n{NEW}\n"


def test_a_new_investigation_drops_the_dry_run_and_nothing_is_decided_meanwhile(world):
    _, fixes, inc, store = world
    fix = fixes.dry_run(inc, change(), "writer")
    fixes.cases.start_investigation(inc)
    assert store.get_incident(inc).code_fix.status == "closed"
    for decide in (lambda: fixes.block(inc, fix.id, "approver", "Too risky"), lambda: fixes.approve(inc, fix.id, "approver"),
                   lambda: fixes.check(inc, fix.id, "approver"), lambda: fixes.settle(inc, fix.id, "approver", False, "No")):
        with pytest.raises(Conflict, match="investigated again"):
            decide()


def test_no_investigation_starts_while_a_pull_request_is_opened(world):
    _, fixes, inc, store = world
    fixes.dry_run(inc, change(), "writer")
    with store.unit() as unit:
        case = unit.get_incident(inc)
        case.code_fix = case.code_fix.model_copy(update={"status": "opening", "branch": "exhibit/x"})
        unit.save_incident(case)
    with pytest.raises(Conflict, match="being opened"):
        fixes.cases.start_investigation(inc)
    fixes.cases.recover_interrupted()  # after a restart nobody is opening it any more
    assert store.get_incident(inc).code_fix.status == "failed"
    fixes.cases.start_investigation(inc)


def test_a_code_fix_that_worked_is_reused_without_ai(world, monkeypatch):
    from app import recall
    hub, fixes, first, store = world
    fix = opened(world)
    merge(hub)
    fixes.check(first, fix.id, "approver")

    def evidence(inc_id, number, code, message):
        store.save_exhibit(f"CODE-{number}", inc_id, {"id": f"CODE-{number}", "type": "code", "repository": "acme/shop",
                                                       "snippets": [{"path": PATH, "code": code}]})
        store.save_exhibit(f"LOG-{number}", inc_id, {"id": f"LOG-{number}", "type": "log", "lines": [{"level": "ERROR", "message": message}]})
        with store.unit() as unit:
            inc = unit.get_incident(inc_id)
            inc.tool_log = [ToolLogEntry(step=1, tool="get_source_code", args={}, summary="", exhibits=[f"CODE-{number}"], duration_ms=1),
                            ToolLogEntry(step=2, tool="get_logs", args={"service": "shop"}, summary="", exhibits=[f"LOG-{number}"], duration_ms=1)]
            unit.save_incident(inc)
        return store.get_incident(inc_id)

    evidence(first, 11, TEXT, "order check failed: 100 requested, order CW-1 has 10")
    with store.unit() as unit:
        inc = unit.get_incident(first)
        inc.causes = [Cause(rank=1, service="shop", cause_type="code_defect", summary="The key ignores the cart", confidence=0.9, claims=[])]
        inc.reviews = [ReviewEntry(timestamp=inc.firing_time, reviewer="approver", decision="accept", reason="Seen in the code")]
        unit.save_incident(inc)
    again = fixes.cases.create_incident(AlertIn(alert_name="Wrong order", service="shop", summary="It happened again")).id
    same = "order check failed: 50 requested, order CW-9 has 10"
    new = evidence(again, 12, TEXT.replace(OLD, NEW), same)
    assert recall.find(store, new, [], "default") is None  # nobody has said yet that it works
    fixes.settle(first, fix.id, "approver", True, "Ordered 100 after 10")
    known = recall.find(store, new, [], "default")
    assert known.incident.id == first and "Deploy the newest version" in known.diagnosis.proposed_action.description
    assert [claim.exhibits for claim in known.diagnosis.causes[0].claims] == [["LOG-12"], ["CODE-12"]]
    assert "faulty lines" in recall.find(store, evidence(again, 13, TEXT, same), [], "default").diagnosis.causes[0].claims[1].text
    assert recall.find(store, evidence(again, 14, "something else", same), [], "default") is None
    assert recall.find(store, evidence(again, 15, TEXT, "the database refused"), [], "default") is None
    assert recall.find(store, new, ["get_logs"], "default") is None


def test_a_key_that_the_diff_cuts_through_stays_hidden(world):
    hub, fixes, inc, _ = world
    hub.text = "-----BEGIN PRIVATE KEY-----\n" + "MIIsecretsecret\n" * 9 + f"-----END PRIVATE KEY-----\n{OLD}\n"
    fix = fixes.dry_run(inc, change(), "writer")
    assert "MIIsecret" not in fix.diff and f"+{NEW}" in fix.diff


@pytest.mark.parametrize("hidden", ["\r", "\u2028", "\u202e", "\u200b", "\x00", "\u3164", "\ufe0f", "\U000e0101"])
def test_characters_that_nobody_can_see_are_refused(world, hidden):
    _, fixes, inc, _ = world
    with pytest.raises(CaseError, match="invisible"):
        fixes.dry_run(inc, change(after=f"{NEW} // ok{hidden}steal();"), "writer")
