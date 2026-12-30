"""From an accepted cause in the code to a checked fix in production.

    checked --approve (another person)--> opening --> open --merged on GitHub--> merged --> working | not_working
    checked --block--> blocked

The dry run only reads. Approval opens a pull request and never merges it: the repository's own tests and rules decide,
and a person merges. After the merge Exhibit reads the code and the running service again.
"""
from __future__ import annotations

import ast
import base64
import difflib
import os
import re
import unicodedata
from pathlib import PurePosixPath
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import quote, urlsplit
from uuid import uuid4

import httpx

from .cases import CaseError, CaseService, Conflict, Forbidden, NotFound, Unavailable
from .schemas import CodeCheck, CodeFix, CodeFixIn, Incident, TimelineEntry
from .store import Unit
from .tools.redact import mask_keys, redact_text
from .tools.source import MAX_BYTES, SHA, repository

# Letters that draw nothing although Unicode does not call them control or format characters.
BLANK = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180f\u3164\uffa0\ufe00-\ufe0f\U000e0000-\U000e0fff]")
STORY = {
    "code_fix_dry_run": "Dry run of a change to {path} by {actor}",
    "practice_deploy": "{actor} activated the isolated practice client configuration",
    "practice_check": "{actor} rechecked the practice client and retry headers",
    "code_fix_blocked": "Code fix blocked by {actor}",
    "code_fix_opened": "Code fix approved by {actor}, pull request {pull} opened",
    "code_fix_failed": "The pull request of the code fix could not be opened",
    "code_fix_settled": "{actor} checked the deployed code fix: it {result}",
}
ACTIVE = ("opening", "open", "merged")


def _hides(code: str) -> bool:
    """Whether the code holds something that a reader cannot see, such as a control character or a change of text direction."""
    rest = code.replace("\r\n", "\n").replace("\n", "").replace("\t", "")
    return bool(BLANK.search(rest)) or any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp", "Cs", "Co", "Cn") for c in rest)


class GitHub:
    def __init__(self, repo: str, token: str, client: httpx.Client) -> None:
        self.repo, self.client = repo, client
        self.headers = {"Accept": "application/vnd.github+json", **({"Authorization": f"Bearer {token}"} if token else {})}

    def call(self, path: str, method: str = "GET", body: Optional[Dict[str, Any]] = None, **params: Any) -> Any:
        res = self.client.request(method, f"https://api.github.com/repos/{self.repo}{path}", headers=self.headers,
                                  json=body, params=params or None)
        if res.status_code >= 400:
            raise Unavailable(f"GitHub refused this step ({res.status_code}).")
        return res.json()

    def head(self) -> Tuple[str, str]:
        branch = self.call("")["default_branch"]
        return branch, self.sha(self.call(f"/commits/{quote(branch, safe='')}")["sha"])

    @staticmethod
    def sha(value: Any) -> str:
        if not isinstance(value, str) or not SHA.fullmatch(value):
            raise Unavailable("GitHub sent an unexpected commit.")
        return value

    def file(self, path: str, ref: str) -> Tuple[str, str]:
        found = self.call(f"/contents/{quote(path)}", ref=ref)
        if not isinstance(found, dict) or found.get("type") != "file" or found.get("size", 0) > MAX_BYTES or found.get("encoding") != "base64":
            raise Unavailable("This file cannot be read as text.")
        try:
            return base64.b64decode(found["content"]).decode("utf-8"), self.sha(found["sha"])
        except ValueError:
            raise Unavailable("This file cannot be read as text.") from None


def health_url(service: str) -> Optional[str]:
    """Set by the operator, never by the incident."""
    for item in os.getenv("EXHIBIT_SERVICE_HEALTH", "").split(","):
        name, _, url = item.strip().partition("=")
        if name == service and urlsplit(url).scheme == "https" and urlsplit(url).hostname:
            return url
    return None


class CodeFixes:
    def __init__(self, cases: CaseService, client: Callable[[], httpx.Client] = lambda: httpx.Client(
            timeout=10, follow_redirects=False, trust_env=False)) -> None:
        self.cases, self.store, self.client = cases, cases.store, client

    # -- helpers --

    def _case(self, unit: Unit, incident_id: str) -> Incident:
        inc = unit.get_incident(incident_id)
        if not inc:
            raise NotFound(f"Incident {incident_id} not found")
        return inc

    def _fix(self, inc: Incident, fix_id: str, *states: str) -> CodeFix:
        if inc.status == "investigating":  # its result would overwrite this decision
            raise Conflict("This incident is being investigated again. Wait for the result")
        fix = inc.code_fix
        if not fix or fix.id != fix_id:
            raise NotFound("This code fix is no longer the newest one")
        if fix.status not in states:
            raise Conflict(f"This code fix is {fix.status.replace('_', ' ')}")
        return fix

    def _save(self, unit: Unit, inc: Incident, fix: CodeFix, event: str, actor: str, **more: Any) -> CodeFix:
        inc.code_fix = fix
        if event in STORY:
            inc.timeline.append(TimelineEntry(time=self.cases.now(), text=STORY[event].format(
                actor=actor, path=fix.path, pull=fix.pull_number, result="works" if fix.status == "working" else "does not work")))
        unit.save_incident(inc)
        unit.audit(inc.id, event, {"actor": actor, "fix_id": fix.id, "path": fix.path, "status": fix.status, **more})
        return fix

    def _github(self, client: httpx.Client, repo: str, write: bool = False) -> GitHub:
        token = os.getenv("EXHIBIT_GITHUB_WRITE_TOKEN", "").strip()
        if write and not token:
            raise Unavailable("Opening pull requests is not set up. The server needs EXHIBIT_GITHUB_WRITE_TOKEN.")
        return GitHub(repo, token or os.getenv("EXHIBIT_V2_GITHUB_TOKEN", "").strip(), client)

    @staticmethod
    def _ready(inc: Incident) -> None:
        if inc.status != "confirmed":
            raise Conflict("Accept the cause first. A code fix needs a cause that a person confirmed")
        if inc.corrected_cause or (inc.proposed_action and inc.proposed_action.status == "blocked"):
            raise Conflict("The proposal was corrected or blocked. A new proposal is required")
        if inc.inconclusive or not inc.causes or not any(
            claim.status == "supported" and claim.exhibits for claim in inc.causes[0].claims
        ):
            raise Conflict("A cited diagnosis is required")

    def _reach(self, work: Callable[[httpx.Client], Any]) -> Any:
        try:
            with self.client() as client:
                return work(client)
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise Unavailable(f"GitHub could not be read ({type(exc).__name__}).") from exc

    # -- steps --

    def dry_run(self, incident_id: str, body: CodeFixIn, actor: str) -> CodeFix:
        """Try the change on the newest version of the file, in memory. Nothing is written to GitHub."""
        inc = self.cases.get(incident_id)
        self._ready(inc)
        if inc.service == "customworks-header-lab":
            raise Conflict("Use the isolated practice preview. GitHub writes are disabled for this lab.")
        repo = repository(inc.service)
        shown = [self.store.get_exhibit(ref) or {} for step in inc.tool_log if step.tool == "get_source_code" for ref in step.exhibits]
        paths = {part["path"] for ex in shown if ex.get("repository") == repo for part in ex.get("snippets", [])}
        if not repo or body.path not in paths:
            raise CaseError("Only a file that this investigation read can be changed here")
        if inc.code_fix and inc.code_fix.status in ACTIVE:
            raise Conflict("An approved code fix is still under way")
        if _hides(body.after):
            raise CaseError("The new code contains invisible characters or line breaks that a reader could not see")
        if body.before == body.after:
            raise CaseError("The new code is the same as the old code")

        def attempt(client: httpx.Client) -> Tuple[str, str, str, str]:
            github = self._github(client, repo)
            _, head = github.head()
            text, blob = github.file(body.path, head)
            return head, blob, text, self._apply(text, body)

        head, blob, text, changed = self._reach(attempt)
        diff = self._diff(text, changed, body.path)
        shown_diff = redact_text(self._diff(mask_keys(text), mask_keys(changed), body.path))
        if self._changed(diff) != self._changed(shown_diff):
            raise CaseError("A new line looks like it contains a password, key or address, so the person who approves could not read it. "
                            "Write it differently, or use an environment variable")
        fix = CodeFix(
            id=f"FIX-{uuid4().hex[:12]}", repository=repo, path=body.path, before=body.before, after=body.after,
            reason=body.reason, author=actor, created_at=self.cases.now(), base_revision=head, file_version=blob, diff=shown_diff,
        )
        with self.store.unit() as unit:
            inc = self._case(unit, incident_id)
            self._ready(inc)
            if inc.code_fix and inc.code_fix.status in ACTIVE:
                raise Conflict("An approved code fix is still under way")
            return self._save(unit, inc, fix, "code_fix_dry_run", actor, base_revision=head)

    @staticmethod
    def _diff(old: str, new: str, path: str) -> str:
        return "\n".join(difflib.unified_diff(old.split("\n"), new.split("\n"), f"a/{path}", f"b/{path}", lineterm=""))

    @staticmethod
    def _changed(diff: str) -> Tuple[List[str], int]:
        """Every new line, and how many lines go. Nobody may approve what redaction hides from them."""
        lines = diff.split("\n")
        return [line for line in lines if line.startswith("+")], sum(line.startswith("-") for line in lines)

    @staticmethod
    def _apply(text: str, fix: Any) -> str:
        found = text.count(fix.before)
        if found != 1:
            raise CaseError("The old code is not in the newest version of the file" if not found
                            else f"The old code appears {found} times. Include more lines so that it is unique")
        changed = text.replace(fix.before, fix.after)
        if PurePosixPath(fix.path).suffix == ".py":
            try:
                ast.parse(changed)
            except SyntaxError as exc:
                raise CaseError(f"The changed file is not valid Python (line {exc.lineno})") from exc
        return changed

    def block(self, incident_id: str, fix_id: str, actor: str, reason: str) -> CodeFix:
        with self.store.unit() as unit:
            inc = self._case(unit, incident_id)
            fix = self._fix(inc, fix_id, "checked").model_copy(update={"status": "blocked", "decided_by": actor, "note": reason})
            return self._save(unit, inc, fix, "code_fix_blocked", actor, reason=reason)

    def approve(self, incident_id: str, fix_id: str, actor: str) -> CodeFix:
        """Open the pull request. The state is saved first, so two approvals cannot open two."""
        if not os.getenv("EXHIBIT_GITHUB_WRITE_TOKEN", "").strip():
            raise Unavailable("Opening pull requests is not set up. The server needs EXHIBIT_GITHUB_WRITE_TOKEN.")
        with self.store.unit() as unit:
            inc = self._case(unit, incident_id)
            fix = self._fix(inc, fix_id, "checked")
            self._ready(inc)
            if actor in (fix.author, inc.submitted_by):
                raise Forbidden("Another person has to approve this. You wrote the fix or reported the incident")
            if inc.service == "customworks-header-lab" or fix.id.startswith("LAB-"):
                raise Conflict("A practice change cannot open a pull request.")
            if fix.repository != repository(inc.service):
                raise Conflict("The repository of this service has changed. Run the dry run again")
            branch = f"exhibit/{inc.id}-{fix.id}".lower()
            fix = self._save(unit, inc, fix.model_copy(update={"status": "opening", "decided_by": actor, "branch": branch}),
                             "code_fix_approved", actor, base_revision=fix.base_revision)

        def publish(client: httpx.Client) -> Dict[str, Any]:
            github = self._github(client, fix.repository, write=True)
            base, head = github.head()
            text, blob = github.file(fix.path, head)
            if blob != fix.file_version:
                raise Conflict("The file changed after the dry run. Run it again")
            github.call("/git/refs", "POST", {"ref": f"refs/heads/{branch}", "sha": head})
            done = github.call(f"/contents/{quote(fix.path)}", "PUT", {
                "branch": branch, "sha": blob, "message": f"Fix {inc.id}: {PurePosixPath(fix.path).name}",
                "content": base64.b64encode(self._apply(text, fix).encode()).decode()})
            pull = github.call("/pulls", "POST", {
                "head": branch, "base": base, "title": f"Fix {inc.id}: {PurePosixPath(fix.path).name}",
                "body": f"{redact_text(fix.reason)}\n\nChecked and approved in Exhibit for incident {inc.id}. "
                        "Exhibit does not merge it. Merge it once the checks pass."})
            return {"status": "open", "pull_number": int(pull["number"]), "commit": github.sha(done["commit"]["sha"]), "base_branch": base,
                    "pull_url": f"https://github.com/{fix.repository}/pull/{int(pull['number'])}"}

        try:
            result = self._reach(publish)
        except CaseError as exc:
            with self.store.unit() as unit:
                inc = self._case(unit, incident_id)
                note = f"{exc} Look for the branch {branch} on GitHub before trying again."
                self._save(unit, inc, fix.model_copy(update={"status": "failed", "note": note}), "code_fix_failed", actor, error=str(exc))
            raise
        with self.store.unit() as unit:
            inc = self._case(unit, incident_id)
            return self._save(unit, inc, fix.model_copy(update=result), "code_fix_opened", actor, pull_request=result["pull_url"])

    def check(self, incident_id: str, fix_id: str, actor: str) -> CodeFix:
        """Read GitHub, and after the merge the code and the running service, again."""
        fix = self._fix(self.cases.get(incident_id), fix_id, "open", "merged")
        service = self.cases.get(incident_id).service
        update = self._reach(lambda client: self._look(client, fix, service))
        with self.store.unit() as unit:
            inc = self._case(unit, incident_id)
            current = self._fix(inc, fix_id, "open", "merged")
            return self._save(unit, inc, current.model_copy(update=update), "code_fix_checked", actor)

    def _look(self, client: httpx.Client, fix: CodeFix, service: str) -> Dict[str, Any]:
        github, now = self._github(client, fix.repository), self.cases.now()
        pull = github.call(f"/pulls/{fix.pull_number}")
        if not pull.get("merged"):
            if pull["state"] == "closed":
                return {"status": "closed", "note": "The pull request was closed without merging."}
            if pull["head"]["sha"] != fix.commit:
                return {"status": "closed", "note": "The pull request was changed after the approval. Run a new dry run."}
            runs = github.call(f"/commits/{fix.commit}/check-runs", per_page=100)["check_runs"]
            bad = sum(r["status"] == "completed" and r["conclusion"] not in ("success", "neutral", "skipped") for r in runs)
            waiting = sum(r["status"] != "completed" for r in runs)
            tests = "none" if not runs else "failed" if bad else "running" if waiting else "passed"
            return {"tests": tests, "check": CodeCheck(checked_at=now)}

        merged = github.sha(pull["merge_commit_sha"])
        _, head = github.head()
        text, _ = github.file(fix.path, head)
        found = CodeCheck(checked_at=now, code_changed=fix.after in text if fix.after.strip() else fix.before not in text)
        url = health_url(service)
        if url:
            try:
                res = client.get(url)
                found.answers = res.status_code == 200
                body = res.json() if found.answers and len(res.content) < 10_000 else {}
                running = body.get("commit") if isinstance(body, dict) else None
                if isinstance(running, str) and SHA.fullmatch(running):
                    found.running_revision = running
                    found.deployed = running == merged or github.call(f"/compare/{merged}...{running}")["status"] in ("ahead", "identical")
            except (httpx.HTTPError, ValueError):
                found.answers = False
        return {"status": "merged", "merged_revision": merged, "check": found}

    def settle(self, incident_id: str, fix_id: str, actor: str, working: bool, note: str) -> CodeFix:
        """A person repeats what the customer did and says whether it works. An answering server alone does not prove it."""
        with self.store.unit() as unit:
            inc = self._case(unit, incident_id)
            fix = self._fix(inc, fix_id, "merged")
            if working and not (fix.check and fix.check.code_changed and fix.check.answers is not False and fix.check.deployed is not False):
                raise Conflict("The newest check does not show the fix running. Check again after the deployment")
            fix = fix.model_copy(update={"status": "working" if working else "not_working", "settled_by": actor, "settled_at": self.cases.now(), "note": note})
            return self._save(unit, inc, fix, "code_fix_settled", actor, working=working, note=note)
