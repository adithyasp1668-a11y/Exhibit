"""CustomWorks only. Open a restricted staging PR or deploy its CI-verified head to disposable Compose."""
import argparse
import base64
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request

from integration.hybrid.customworks import catalogue, CI_SHA
from integration.hybrid.staging import (BRANCH, FILE, check_revision, confirm, deploy, emit,
                                        manifest, proposal, request, require)

REPO = "arnavpaniya/CustomWorks"
ROOT = "https://api.github.com/repos/" + REPO


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


class Github:
    def __init__(self, public_read=False):
        self.client = build_opener(ProxyHandler({}), NoRedirect())
        if public_read:
            self.headers = {"Accept": "application/vnd.github+json", "User-Agent": "Exhibit-staging"}
            return
        token = os.environ.pop("EXHIBIT_GITHUB_TOKEN", "")
        require(token.isascii() and token.replace("_", "").isalnum(), "Missing or invalid scoped credential")
        self.headers = {"Accept": "application/vnd.github+json", "Authorization": "Bearer " + token,
                        "User-Agent": "Exhibit-staging", "Content-Type": "application/json"}

    def call(self, path, method="GET", body=None):
        require("Authorization" in self.headers or method == "GET", "Read-only client")
        data = None if body is None else json.dumps(body).encode()
        req = Request(ROOT + "/" + path, headers=self.headers, method=method, data=data)
        try:
            with self.client.open(req, timeout=12) as response:
                return json.loads(response.read(2_000_000))
        except HTTPError as error:
            raise RuntimeError(f"GitHub HTTP {error.code}. Check permissions, branch and existing changes.") from None
        except (URLError, OSError, ValueError):
            raise RuntimeError("GitHub outcome uncertain. Reconcile branch and PR before another action.") from None

    def base(self):
        return check_revision(self.call("git/ref/heads/" + BRANCH)["object"]["sha"])

    def config(self, sha):
        result = self.call("contents/" + FILE + "?ref=" + check_revision(sha))
        require(result["type"] == "file" and result["path"] == FILE and result["encoding"] == "base64"
                and result["size"] <= 256, "Invalid manifest")
        return base64.b64decode(result["content"]).decode(), check_revision(result["sha"])


def branch_name(digest):
    return "exhibit-fix-" + digest[:16]


def create_pr(api, base, digest, expires):
    original, blob = api.config(base)
    require(api.base() == base and proposal(base, original) == digest and time.monotonic() < expires,
            "Approval expired or staging changed")
    branch = branch_name(digest)
    # A deterministic reference conflicts on duplicate delivery. Never overwrite an existing branch.
    api.call("git/refs", "POST", {"ref": "refs/heads/" + branch, "sha": base})
    require(time.monotonic() < expires, "Approval expired")
    result = api.call("contents/" + FILE, "PUT", {
        "branch": branch, "sha": blob, "message": "Restore isolated catalogue listener to 4000",
        "content": base64.b64encode(manifest(4000).encode()).decode()})
    head = check_revision(result["commit"]["sha"])
    require(api.config(head)[0] == manifest(4000) and api.base() == base and time.monotonic() < expires,
            "Change drift. Review the branch manually")
    pr = api.call("pulls", "POST", {"head": branch, "base": BRANCH, "title": "Restore staging catalogue port",
                  "body": f"Local staging only. Restore 4001 to 4000. Plan {digest}. No automatic merge."})
    require(pr["head"]["sha"] == head and pr["base"]["sha"] == base, "Review PR drift")
    return pr["number"], head


def inspect_pr(api, number):
    require(type(number) is int and number > 0, "Invalid PR")
    pr = api.call(f"pulls/{number}")
    base = api.base()
    digest = proposal(base, api.config(base)[0])
    require(pr["state"] == "open" and not pr["draft"] and pr["base"]["ref"] == BRANCH
            and pr["base"]["sha"] == base and pr["head"]["repo"]["full_name"] == REPO
            and pr["head"]["ref"] == branch_name(digest) and pr["changed_files"] == 1,
            "Unexpected PR or base drift")
    head = check_revision(pr["head"]["sha"])
    files = api.call(f"pulls/{number}/files")
    content, blob = api.config(head)
    require(len(files) == 1 and files[0]["filename"] == FILE and files[0]["status"] == "modified"
            and files[0]["sha"] == blob and content == manifest(4000), "Unexpected diff")
    query = urlencode({"head_sha": head, "event": "pull_request", "per_page": 1})
    runs = api.call("actions/workflows/security.yml/runs?" + query)["workflow_runs"]
    run = runs[0] if len(runs) == 1 else None
    linked = bool(run and run["head_sha"] == head and run["head_branch"] == branch_name(digest)
                  and any(p["number"] == number and p["base"]["sha"] == base for p in run["pull_requests"]))
    ready = linked and run["status"] == "completed" and run["conclusion"] == "success"
    return {"number": number, "base": base, "head": head, "plan": digest,
            "run_id": run.get("id") if linked else None,
            "status": run["status"] if linked else "missing_or_stale",
            "conclusion": run["conclusion"] if linked else None, "eligible_for_review": ready}


def checked_head(api, number):
    status = inspect_pr(api, number)
    require(status["eligible_for_review"], "Required Security checks missing, stale, pending or failed")
    return status["head"], manifest(4000), status["plan"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("preview", "open", "status", "deploy"))
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--pr", type=int)
    parser.add_argument("--rehearse-base", action="store_true",
                        help="In disposable staging only, demonstrate the failing PR base before applying the fix")
    args = parser.parse_args()
    if args.rehearse_base and args.mode != "deploy":
        parser.error("--rehearse-base requires deploy")
    api = Github()
    if args.mode == "status":
        status = inspect_pr(api, args.pr)
        emit("ci", **status)
        raise SystemExit(0 if status["eligible_for_review"] else 1)
    if args.mode != "deploy":
        base = api.base()
        digest = proposal(base, api.config(base)[0])
        emit("preview", repo=REPO, branch=BRANCH, base=base, plan=digest, file=FILE, old=4001, new=4000)
        if args.mode == "preview":
            return
    require(args.repo is not None, "Supply a local CustomWorks repo for staging")
    if args.mode == "open":
        confirm("TEST CATALOGUE LOCALLY")
        with catalogue(args.repo, CI_SHA) as (_, compose):
            require(request(compose, 4000), "Isolated correction test failed")
        expires = time.monotonic() + 180
        confirm("OPEN PR " + digest[:16])
        number, head = create_pr(api, base, digest, expires)
        emit("opened", number=number, head=head)
    else:
        checked = checked_head(api, args.pr)
        head, content, digest = checked
        emit("staging_preview", head=head, plan=digest, port=4000, target="disposable-compose")
        expires = time.monotonic() + 180
        confirm(("REHEARSE AND DEPLOY STAGING " if args.rehearse_base else "DEPLOY STAGING ") + head)
        require(time.monotonic() < expires, "Approval expired")
        with catalogue(args.repo, CI_SHA) as (_, compose):
            if args.rehearse_base:
                require(request(compose, 4000), "Staging control failed")
                base = api.base()
                original = api.config(base)[0]
                require(proposal(base, original) == digest and time.monotonic() < expires,
                        "Staging baseline or approval changed")
                emit("control", base=base, http_status=200)
                deploy(compose, base, original, inject=True)
            require(checked_head(api, args.pr) == checked and time.monotonic() < expires,
                    "Approval expired or PR changed")
            deploy(compose, head, content)
        emit("verified_staging_removed", head=head, orders=0)


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, KeyError, ValueError, TypeError, IndexError) as error:
        raise SystemExit(str(error) if isinstance(error, RuntimeError) else "Unexpected GitHub response") from None
