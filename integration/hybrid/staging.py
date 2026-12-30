"""Apply only a reviewed CustomWorks port manifest to disposable Compose staging."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

from integration.hybrid.customworks import catalogue, invoke, PROBE, CI_SHA as SHA

FILE = "exhibit-staging/catalogue.json"
BRANCH = "exhibit-ci-fixes"


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def manifest(port):
    return json.dumps({"app_revision": SHA, "port": port}, indent=2) + "\n"


def check_revision(value):
    require(re.fullmatch("[a-f0-9]{40}", value), "Invalid Git revision")
    return value


def proposal(base, original):
    check_revision(base)
    require(original == manifest(4001), "No supported port mismatch at this revision")
    return hashlib.sha256((base + FILE + original + manifest(4000)).encode()).hexdigest()


def emit(stage, **result):
    print(json.dumps(dict(stage=stage, observed_at=datetime.now(timezone.utc).isoformat(),
                          app_revision=SHA, **result)), flush=True)


def confirm(message):
    print("Type " + message + " to authorize this operation", file=sys.stderr)
    require(input().strip() == message, "Cancelled")


def request(compose, port):
    # Read only the synthetic catalogue. A failed HTTP read cannot establish a configuration error alone.
    try:
        raw = invoke(*compose, "exec", "-T", "api", "node", "-e",
                     PROBE.replace(":4000/", f":{port}/"), limit=10)
        response = json.loads(raw)
        return response["status"] == 200 and response["products"] == 1
    except (RuntimeError, subprocess.TimeoutExpired, ValueError, LookupError):
        return False


def validate_candidate(content):
    """Reject drift from the catalogue health target before any Docker operation."""
    require(content == manifest(4000), "Blocked: candidate must match the pinned app and health target 4000")


def deploy(compose, revision, content, *, inject=False):
    if not inject:
        validate_candidate(content)
    check_revision(revision)
    port = 4001 if inject else 4000
    require(content == manifest(port), "Unknown artifact, port or file content")
    require(compose[:3] == ["docker", "compose", "--project-name"] and
            re.fullmatch("exhibit-cw-[a-f0-9]{12}", compose[3]), "Outside temporary staging")
    # Only fixed fields reach Compose. No command, branch code or image comes from the proposal.
    override = Path(compose[-1]).parent / "port.json"
    override.write_text(json.dumps({"services": {"api": {"environment": {"PORT": str(port)},
                         "labels": {"exhibit.config-sha": revision}}}}))
    args = [*compose, "-f", str(override)]
    invoke(*args, "up", "-d", "--no-deps", "--force-recreate", "api")
    container = invoke(*args, "ps", "-q", "api")
    require(re.fullmatch("[a-f0-9]{64}", container), "Missing API container")
    label = invoke("docker", "inspect", "--format", '{{index .Config.Labels "exhibit.config-sha"}}', container)
    require(label == revision, "Wrong deployed revision")
    until = time.monotonic() + 35
    while not request(args, port):
        require(time.monotonic() < until, "Catalogue unavailable at configured port")
        time.sleep(1)
    expected = request(args, 4000)
    require(expected != inject, "Catalogue behavior differs from plan")
    emit("wrong_port" if inject else "restored", config_revision=revision, running_port=port,
         configured_port_verified=True, expected_port_ok=expected, http_status=200 if expected else None)


def rehearse(repo):
    confirm("APPROVE LOCAL CATALOGUE REHEARSAL")
    with tempfile.TemporaryDirectory(prefix="exhibit-git-") as tmp:
        def git(*args):
            return invoke("git", "-C", tmp, "-c", "user.name=Exhibit local rehearsal",
                          "-c", "user.email=lab@example.invalid", "-c", "commit.gpgsign=false",
                          "-c", "core.hooksPath=/dev/null", *args)

        git("init", "-q", "-b", BRANCH)
        git("fetch", "--quiet", "--no-tags", str(repo.resolve()), SHA)
        git("update-ref", "refs/heads/" + BRANCH, SHA)
        # Populate the temporary index only. Never check out or edit customer files.
        git("read-tree", SHA)
        path = Path(tmp) / FILE
        path.parent.mkdir()

        def commit(port):
            path.write_text(manifest(port))
            git("add", "--", FILE)
            git("commit", "-q", "-m", "Isolated catalogue configuration")
            return git("rev-parse", "HEAD")

        with catalogue(repo, SHA) as (project, compose):
            require(request(compose, 4000), "Baseline failed")
            emit("baseline", project=project, http_status=200)
            broken = commit(4001)
            deploy(compose, broken, path.read_text(), inject=True)
            digest = proposal(broken, git("show", "HEAD:" + FILE) + "\n")
            git("switch", "-q", "-c", "exhibit-fix-" + digest[:12])
            fixed = commit(4000)
            require(git("diff", "--name-only", broken, fixed) == FILE and
                    git("rev-parse", "HEAD^") == broken, "Unexpected change")
            git("diff", "--check", broken, fixed)
            emit("tested_diff", base=broken, head=fixed, plan=digest, file=FILE)
            require(git("rev-parse", BRANCH) == broken and git("rev-parse", "HEAD") == fixed,
                    "Staging moved")
            deploy(compose, fixed, git("show", fixed + ":" + FILE) + "\n")
    emit("cleanup", removed=True, mode="local_git", github_write=False, orders=0)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Supply local CustomWorks Git root")
    rehearse(Path(sys.argv[1]))
