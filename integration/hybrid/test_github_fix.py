import base64
from contextlib import nullcontext
import sys
import time

import pytest

from integration.hybrid import github_fix as gh
from integration.hybrid import staging

BASE, HEAD, BLOB = "1" * 40, "2" * 40, "3" * 40
PLAN = gh.proposal(BASE, gh.manifest(4001))
BRANCH = gh.branch_name(PLAN)


class Fixture:
    def __init__(self):
        self.writes = []
        self.pr = {"state": "open", "number": 12, "draft": False, "changed_files": 1,
                   "base": {"ref": gh.BRANCH, "sha": BASE},
                   "head": {"repo": {"full_name": gh.REPO}, "ref": BRANCH, "sha": HEAD}}
        self.files = [{"filename": gh.FILE, "status": "modified", "sha": BLOB}]
        self.run = {"head_sha": HEAD, "head_branch": BRANCH, "conclusion": "success",
                    "status": "completed", "pull_requests": [{"number": 12, "base": {"sha": BASE}}]}

    def base(self):
        return BASE

    def config(self, sha):
        return gh.manifest(4001 if sha == BASE else 4000), BLOB

    def call(self, path, method="GET", body=None):
        if method != "GET":
            self.writes.append((method, path, body))
        if path == "git/refs":
            return {}
        if path == "contents/" + gh.FILE:
            return {"commit": {"sha": HEAD}}
        if path.startswith("actions/workflows/security.yml/runs?"):
            return {"workflow_runs": [self.run]}
        if path == "pulls/12/files":
            return self.files
        assert path in ("pulls", "pulls/12")
        return self.pr


def test_restricted_scope_and_ci():
    api = Fixture()
    assert gh.create_pr(api, BASE, PLAN, time.monotonic()+60) == (12, HEAD)
    first, edit, pr = api.writes
    assert first == ("POST", "git/refs", {"ref": "refs/heads/"+BRANCH, "sha": BASE})
    assert edit[:2] == ("PUT", "contents/"+gh.FILE)
    assert base64.b64decode(edit[2]["content"]).decode() == gh.manifest(4000)
    assert edit[2]["branch"] == BRANCH and pr[2]["base"] == "exhibit-ci-fixes"
    assert gh.checked_head(api, 12) == (HEAD, gh.manifest(4000), PLAN)
    assert len(api.writes) == 3


@pytest.mark.parametrize("change", ["fork", "default", "extra", "bad_path", "red", "old", "missing", "draft"])
def test_unsafe_pr_blocked(change):
    api = Fixture()
    if change == "fork":
        api.pr["head"]["repo"]["full_name"] = "other/CustomWorks"
    if change == "default":
        api.pr["base"]["ref"] = "main"
    if change == "extra":
        api.pr["changed_files"] = 2
    if change == "bad_path":
        api.files[0]["filename"] = "backend/server.js"
    if change == "red":
        api.run["conclusion"] = "failure"
    if change == "old":
        api.run["head_sha"] = BASE
    if change == "missing":
        api.run["pull_requests"] = []
    if change == "draft":
        api.pr["draft"] = True
    with pytest.raises(RuntimeError):
        gh.checked_head(api, 12)
    assert not api.writes


def test_stale_authorization_never_creates_branch():
    api = Fixture()
    with pytest.raises(RuntimeError):
        gh.create_pr(api, HEAD, PLAN, time.monotonic()+90)
    with pytest.raises(RuntimeError):
        gh.create_pr(api, BASE, PLAN, time.monotonic()-1)
    assert not api.writes


@pytest.mark.parametrize("state", ["pending", "failed", "stale", "success"])
def test_status_read_only(state):
    api = Fixture()
    if state == "pending":
        api.run.update(status="in_progress", conclusion=None)
    if state == "failed":
        api.run["conclusion"] = "failure"
    if state == "stale":
        api.run["pull_requests"] = []
    status = gh.inspect_pr(api, 12)
    assert status["eligible_for_review"] == (state == "success")
    assert (status["status"] == "missing_or_stale") == (state == "stale")
    assert not api.writes


def test_wrong_content_and_target_blocked():
    with pytest.raises(RuntimeError):
        gh.proposal(BASE, gh.manifest(4000))
    with pytest.raises(RuntimeError):
        staging.deploy([], BASE, gh.manifest(4001))
    with pytest.raises(RuntimeError):
        staging.deploy(["docker", "compose", "--project-name", "live"], BASE, gh.manifest(4000))


@pytest.mark.parametrize("drift", [False, True])
def test_rehearsal_checks_again_before_repair(monkeypatch, drift):
    api = Fixture()
    steps = []
    monkeypatch.setattr(sys, "argv", ["github_fix", "deploy", "--pr", "12", "--repo", ".", "--rehearse-base"])
    monkeypatch.setattr(gh, "Github", lambda: api)
    monkeypatch.setattr(gh, "catalogue", lambda repo, revision: nullcontext(("sandbox", [])))
    monkeypatch.setattr(gh, "request", lambda compose, port: port == 4000)
    monkeypatch.setattr("builtins.input", lambda: "REHEARSE AND DEPLOY STAGING " + HEAD)

    def deploy(compose, revision, content, inject=False):
        steps.append((revision, inject))
        if drift:
            api.run["conclusion"] = "failure"

    monkeypatch.setattr(gh, "deploy", deploy)
    if drift:
        with pytest.raises(RuntimeError, match="Security checks"):
            gh.main()
        assert steps == [(BASE, True)]
    else:
        gh.main()
        assert steps == [(BASE, True), (HEAD, False)]
    assert not api.writes
