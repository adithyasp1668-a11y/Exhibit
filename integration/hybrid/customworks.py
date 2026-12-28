"""WSL/Linux only. Isolated catalogue verification, using the existing pinned Compose lab."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1] / "customworks"
SHA = "a38bf7aae3591c281b5a23caf97e2c5c1e02d7a9"
CI_SHA = "72d248b434734420a1c0be85112a625a8c1aab4a"
PROBE = """
const start = performance.now();
fetch('http://127.0.0.1:4000/api/products/public', {signal:AbortSignal.timeout(5000), redirect:'error'})
.then(async response => {
    const {products} = await response.json();
    const item = products?.[0];
    if(response.status !== 200 || products?.length !== 1 || item.id !== 'cw-demo' ||
       item.name !== 'Exhibit test mug' || Number(item.price) !== 250 || item.stock !== 12)
        process.exit(1);
    console.log(JSON.stringify({status:response.status,products:products.length,
                                duration_ms:Math.round(performance.now()-start)}));
}).catch(() => process.exit(1));
"""


def invoke(*args, limit=120):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CW_", "COMPOSE_"))}
    result = subprocess.run(args, capture_output=True, timeout=limit, env=env)
    if result.returncode:
        raise RuntimeError(f"Failed {args[0]} operation ({result.returncode}). Output withheld.")
    return result.stdout.decode().strip()


@contextmanager
def catalogue(repo, revision=SHA):
    if revision not in (SHA, CI_SHA):
        raise ValueError("Unsupported catalogue revision")
    project = "exhibit-cw-" + uuid4().hex[:12]
    with tempfile.TemporaryDirectory(prefix="exhibit-cw-") as folder:
        target = Path(folder)
        for name in ("compose.yaml", "catalog.sql", "prepare.py"):
            shutil.copyfile(ROOT / name, target / name)
        print("Preparing pinned catalogue", revision, file=sys.stderr, flush=True)
        flags = ["--ci-repair"] if revision == CI_SHA else []
        invoke(sys.executable, str(target / "prepare.py"), str(repo.resolve()), *flags)
        source = target / ".local" / revision
        if not (source / "package-lock.json").is_file():
            raise RuntimeError("Pinned source unavailable")
        print("Installing locked dependencies without lifecycle scripts", file=sys.stderr, flush=True)
        invoke("docker", "run", "--rm", "--user", f"{os.getuid()}:{os.getgid()}", "-e", "HOME=/tmp",
               "-v", str(source) + ":/app", "-w", "/app", "node:24-bookworm-slim",
               "npm", "ci", "--omit=dev", "--ignore-scripts", "--no-audit", "--no-fund", limit=360)
        compose = ["docker", "compose", "--project-name", project, "--env-file",
                   str(target / ".local/lab.env"), "-f", str(target / "compose.yaml")]
        print("Starting temporary internal network", project, file=sys.stderr, flush=True)
        try:
            invoke(*compose, "up", "-d", "--wait", "--wait-timeout", "90", limit=240)
            if invoke("docker", "network", "inspect", project + "_lab", "--format", "{{.Internal}}") != "true":
                raise RuntimeError("Expected an internal network")
            yield project, compose
            if invoke(*compose, "exec", "-T", "database", "psql", "-U", "exhibit", "-d", "catalog",
                      "-Atc", "SELECT count(*) FROM orders") != "0":
                raise RuntimeError("Unexpected orders")
            print("Verified zero orders", file=sys.stderr, flush=True)
        finally:
            invoke(*compose, "down", "--timeout", "8")
            if invoke("docker", "ps", "-aq", "--filter", "label=com.docker.compose.project=" + project):
                raise RuntimeError("Check temporary project cleanup")
            print("Removed temporary project", project, file=sys.stderr, flush=True)


def run(repo):
    with catalogue(repo) as (project, compose):
        response = json.loads(invoke(*compose, "exec", "-T", "api", "node", "-e", PROBE))
    print(json.dumps(dict(service="customworks", environment=project, deployed_sha=SHA,
                          observed_at=datetime.now(timezone.utc).isoformat(), evidence_id="obs-"+uuid4().hex,
                          source="GET /api/products/public", observation=response, orders=0)))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Supply the local CustomWorks Git root")
    run(Path(sys.argv[1]))
