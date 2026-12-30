"""Export only runtime code from the pinned CustomWorks commit. No checkout or repo writes."""
import secrets
import subprocess
import sys
from pathlib import Path

revision = "a38bf7aae3591c281b5a23caf97e2c5c1e02d7a9"
if sys.argv[2:] == ["--ci-repair"]:
    revision = "72d248b434734420a1c0be85112a625a8c1aab4a"
elif len(sys.argv) != 2:
    raise SystemExit("Supply a local CustomWorks repo and optionally --ci-repair")
root = Path(__file__).resolve().parent / ".local"
root.mkdir(mode=0o700, exist_ok=True)
dest = root / revision
git = ["git", "-C", sys.argv[1]]
paths = ["package.json", "package-lock.json", "server.js", "store.js", "routes",
         "jobs", "middleware", "schemas", "security", "services", "utils"]
archive = subprocess.check_output(git + ["archive", revision + ":backend", *paths])
dest.mkdir(exist_ok=True)
subprocess.run(["tar", "-xf", "-", "-C", str(dest)], input=archive, check=True)
settings = root / "lab.env"
if not settings.exists():
    settings.write_text(f"CW_SOURCE=./.local/{revision}\nCW_DB={secrets.token_hex(24)}\nCW_JWT={secrets.token_hex(32)}\n")
    settings.chmod(0o600)
print("Prepared isolated backend", revision)
