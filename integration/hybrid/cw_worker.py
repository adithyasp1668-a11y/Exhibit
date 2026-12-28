"""One isolated Compose instance. Windows host sends fixed verbs over a private pipe."""
import json
import sys
from contextlib import redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from integration.hybrid.customworks import catalogue, CI_SHA, invoke
from integration.hybrid.staging import deploy, manifest, request, require
from integration.hybrid.watch import PROBE

BASE = "786936802a0679edf91e07fd4284ded8ed9892d5"
HEAD = "bcc3747674cb72fd85174c4d22bd7f08611e97eb"
# Only an explicit refusal is classified as such. A timeout cannot prove a wrong port.
CHECK = PROBE.replace("catch {}", "catch (e) { if(e.cause?.code==='ECONNREFUSED') code='refused' }")


def sample(compose):
    trace = uuid4().hex
    script = "console.log(process.env.PORT);" + CHECK
    raw = invoke(*compose, "exec", "-T", "api", "node", "-e", script, trace, limit=12)
    port, reply = raw.splitlines()
    code, valid, duration = json.loads(reply)
    require(port in ("4000", "4001"), "Unrecognized port")
    container = invoke(*compose, "ps", "-q", "api")
    health = invoke("docker", "inspect", "--format", "{{json .Config.Healthcheck.Test}}", container)
    require("http://127.0.0.1:4000/api/products/public" in health, "Unexpected health target")
    revision = invoke("docker", "inspect", "--format", '{{index .Config.Labels "exhibit.config-sha"}}', container)
    require((revision, port) in ((BASE, "4001"), (HEAD, "4000")), "Unexpected config revision")
    require((code == "refused" and not valid and request(compose, 4001)) or
            (code == 200 and valid), "Probe was inconclusive")
    return dict(port=port, sha=revision, trace=trace, healthy=valid, duration=duration)


def run(repo):
    with catalogue(repo, CI_SHA) as (project, compose):
        require(request(compose, 4000), "Control failed")
        print(json.dumps(dict(project=project, control=True)), flush=True)
        phase = "control"
        for line in sys.stdin:
            verb, _, deadline = line.strip().partition(" ")
            if verb == "stop":
                break
            if verb == "base" and phase == "control":
                with redirect_stdout(sys.stderr):
                    deploy(compose, BASE, manifest(4001), inject=True)
                phase = "base"
            elif verb == "repair" and phase == "base":
                before = sample(compose)
                require(before["sha"] == BASE and not before["healthy"], "Base drift")
                require(datetime.now(timezone.utc) < datetime.fromisoformat(deadline), "Approval expired")
                with redirect_stdout(sys.stderr):
                    deploy(compose, HEAD, manifest(4000))
                phase = "fixed"
            elif verb != "read" or phase == "control":
                raise RuntimeError("Unexpected operation")
            print(json.dumps(sample(compose)), flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
