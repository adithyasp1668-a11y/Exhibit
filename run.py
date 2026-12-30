"""Checks the settings and starts Exhibit on this computer: the backend on port 8000 and the website on port 3000.

    python run.py                 check, then start both. Ctrl+C stops them
    python run.py check           only check
    python run.py init FOLDER     new codes, keys and settings for the CustomWorks staging rehearsal

--env FILE uses that file instead of .env. --build builds the website first and serves that, instead of the dev server.
Nothing here sends an event, causes a fault, approves or changes anything. No message contains a code or key.
"""

from __future__ import annotations

import argparse
import os
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from importlib.util import find_spec
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
BACKEND, FRONTEND = ROOT / "backend", ROOT / "frontend"
NEXT = FRONTEND / "node_modules" / "next" / "dist" / "bin" / "next"
TEMPLATE = ROOT / "integration" / "hybrid" / "staging.env.example"
PLUGIN = "v2_investigation.integration:investigate"
INSTALL = f'Run "{sys.executable}" -m pip install -r backend/requirements.txt'
PACKAGES = ("cryptography", "dotenv", "fastapi", "google.adk", "google.genai", "networkx", "sqlalchemy", "uvicorn", "yaml")
STARTS_IN = 90  # seconds for the backend's first answer
sys.path.insert(0, str(BACKEND))


class Found:
    """What the checks say. An error stops the start, a warning does not."""

    def __init__(self) -> None:
        self.errors, self.warnings, self.notes = [], [], []

    def show(self) -> bool:
        for label, items in (("ok", self.notes), ("WARNING", self.warnings), ("ERROR", self.errors)):
            for item in items:
                print(f"  {label}: {item}", flush=True)
        return not self.errors


def load(file) -> None:
    """The settings file. What the shell already sets wins over .env, but an --env file wins over the shell."""
    from dotenv import load_dotenv

    if file is None:
        load_dotenv(ROOT / ".env")
        return
    if not file.is_file():
        raise SystemExit(f"ERROR: {file} does not exist.")
    load_dotenv(file, override=True)
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"  # so that the backend does not mix in .env


def on(name: str) -> bool:
    return os.getenv(name, "").strip() == "1"


def answers(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=1):
            return True
    except OSError:
        return False


# --- checks ---


def installed(name: str) -> bool:
    try:
        return find_spec(name) is not None
    except ImportError:  # the package around it is missing
        return False


def check_programs(found: Found) -> bool:
    """Whether the backend's modules can be loaded, so that its settings can be checked too."""
    if sys.version_info < (3, 12):
        found.errors.append(f"Python 3.12 or newer is needed. This is {sys.version.split()[0]}.")
        return False
    missing = [name for name in PACKAGES if not installed(name)]
    if missing:
        found.errors.append(f"Python packages are missing: {', '.join(missing)}. {INSTALL}")
        return False
    if not shutil.which("node"):
        found.errors.append("Node.js is missing. Install version 22 or newer.")
    elif not NEXT.is_file():
        found.errors.append("The website's packages are missing. Run npm ci --prefix frontend")
    return True


def check_ports(found: Found) -> None:
    for port, what in ((8000, "backend"), (3000, "website")):
        if answers("127.0.0.1", port):
            found.errors.append(f"Port {port} is in use, and the {what} needs it. Stop the other program.")


def check_basics(found: Found) -> None:
    from app.auth import load_reviewers
    from app.gemini_client import available_providers, selected_provider

    named = [item for item in os.getenv("EXHIBIT_REVIEWERS", "").split(",") if item.strip()]
    usable = load_reviewers()
    if not named:
        found.warnings.append("EXHIBIT_REVIEWERS is empty, so nobody can sign in.")
    elif len(usable) < len(named):
        found.errors.append(f"EXHIBIT_REVIEWERS: {len(named) - len(usable)} of {len(named)} entries cannot be used. "
                            "Each needs name:code, with a code of its own of 16 characters or more.")
    origin = website()
    if origin not in ("http://localhost:3000", "http://127.0.0.1:3000"):
        found.warnings.append(f"FRONTEND_ORIGIN is {origin}. Signing in on this computer needs http://localhost:3000.")
    database = os.getenv("EXHIBIT_DB_PATH")
    if database and not (ROOT / database).resolve().parent.is_dir():
        found.errors.append("EXHIBIT_DB_PATH is in a folder that does not exist.")
    try:
        if selected_provider() not in available_providers():
            from intelligence import failover

            other = next(iter(available_providers()), None)
            if other and failover.order(selected_provider(), available_providers().__contains__) == [other]:
                found.warnings.append(f"No key for {selected_provider()}, so {other} answers instead.")
            else:
                found.warnings.append(f"No key for {selected_provider()}, so V1 investigations have no AI diagnosis.")
    except ValueError as error:
        found.errors.append(str(error))


def check_v2(found: Found) -> None:
    """The same readers that the backend uses, so both refuse the same settings."""
    from app import autopilot_policy
    from app.v2 import policy, sandbox
    from app.v2.access import ConfigError, load_members, load_sources
    from app.v2.contract import load_workflows
    from app.v2.incidents import load_investigator
    from app.v2.memory import load_module

    def read(what):
        try:
            return what()
        except (ConfigError, OSError, ValueError) as error:
            found.errors.append(str(error))

    if autopilot_policy.enabled():
        found.errors.append("EXHIBIT_V2 and EXHIBIT_AUTOPILOT can't both be 1. V2 needs a person for every change.")
    sources = {(s.workspace, s.environment, s.name) for s in (read(load_sources) or {}).values()}
    members = read(load_members) or {}
    policies = read(policy.read) or []
    workflows = os.getenv("EXHIBIT_V2_WORKFLOWS", "")
    if workflows:
        read(lambda: load_workflows(ROOT / workflows))
    investigator = os.getenv("EXHIBIT_V2_INVESTIGATOR", "")
    read(load_investigator)
    read(load_module)
    check_sandbox(found, read(sandbox.read) or [], members)
    if not sources:
        found.warnings.append("EXHIBIT_V2_SOURCES is empty, so no monitor can open an incident.")
    if not members:
        found.warnings.append("EXHIBIT_V2_MEMBERS is empty, so nobody sees V2.")
    if not investigator:
        found.warnings.append("EXHIBIT_V2_INVESTIGATOR is empty, so a person has to find every cause.")
    check_people(found, members, policies)
    check_ports_binding(found, sources, investigator)
    check_gemini(found, {(workspace, environment) for workspace, environment, _ in sources}, investigator)


def check_sandbox(found: Found, sandboxes, members) -> None:
    roles = {tuple(part.strip() for part in item.split(":", 1)) for item in os.getenv("EXHIBIT_ROLES", "").split(",")}
    for entry in sandboxes:
        name = f"{entry.workspace}/{entry.environment}"
        found.notes.append(f"{name}: test faults can be started here: {', '.join(entry.scenarios)}.")
        starters = [actor for actor, workspace in members.items() if workspace == entry.workspace
                    and {(actor, "operator"), (actor, "lab_operator")} <= roles]
        if not starters:
            found.warnings.append(f"{name}: nobody may start a test fault. It needs the roles operator and lab_operator in EXHIBIT_ROLES.")


def check_people(found: Found, members, policies) -> None:
    from app.auth import load_reviewers
    from app.v2.access import may_review

    strangers = sorted(set(members) - set(load_reviewers().values()))
    if strangers:
        found.errors.append(f"EXHIBIT_V2_MEMBERS names {', '.join(strangers)}, who cannot sign in. Add them to EXHIBIT_REVIEWERS.")
    changing = [entry for entry in policies if entry.mode == "controlled"]
    if not changing:
        found.notes.append("Read-only: no environment allows changes.")
        return
    check_signing_key(found)
    for entry in changing:
        name = f"{entry.workspace}/{entry.environment}"
        able = [actor for actor in members if may_review(members, actor, entry.workspace)]
        if len(able) < (2 if entry.separate_approver else 1):
            found.warnings.append(f"{name}: not enough reviewers to approve a change that somebody else proposed.")
        if entry.executor is None:
            found.warnings.append(f"{name}: the policy names no executor, so nothing can be changed.")
            continue
        parts = urlsplit(entry.executor.url)
        if answers(parts.hostname, parts.port or (443 if parts.scheme == "https" else 80)):
            found.notes.append(f"{name}: the executor answers.")
        else:
            found.notes.append(f"{name}: no executor at {entry.executor.url} yet. Start it before proposing a change.")


def check_signing_key(found: Found) -> None:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import load_pem_private_key

    try:
        if isinstance(load_pem_private_key(Path(os.environ["APPROVAL_SIGNING_KEY_FILE"]).read_bytes(), None), Ed25519PrivateKey):
            return
    except (KeyError, OSError, TypeError, ValueError):
        pass
    found.errors.append("APPROVAL_SIGNING_KEY_FILE must be the path of an Ed25519 private key without a password. No plan can be approved without it.")


def check_ports_binding(found: Found, sources, investigator: str) -> None:
    binding = os.getenv("EXHIBIT_V2_PORT_BINDING", "")
    if not binding:
        return
    parts = binding.split("/")
    if len(parts) != 8:
        found.errors.append("EXHIBIT_V2_PORT_BINDING needs workspace/environment/service/dependency/source/KEY/source/KEY.")
        return
    workspace, environment, _, _, current, _, intended, _ = parts
    if current == intended:
        found.errors.append("EXHIBIT_V2_PORT_BINDING must name two different sources.")
    for name in sorted({current, intended}):
        if (workspace, environment, name) not in sources:
            found.errors.append(f"EXHIBIT_V2_PORT_BINDING names the source {name}, but EXHIBIT_V2_SOURCES has no "
                                f"{workspace}/{name}@{environment}.")
    if investigator != PLUGIN:
        found.warnings.append(f"EXHIBIT_V2_PORT_BINDING is only used with EXHIBIT_V2_INVESTIGATOR={PLUGIN}.")


def check_gemini(found: Found, places, investigator: str) -> None:
    scope = os.getenv("EXHIBIT_V2_GEMINI_SCOPE", "")
    if not scope:
        found.notes.append("V2 investigations use the local rules only. Nothing is sent to Gemini.")
        return
    missing = [name for name in ("EXHIBIT_V2_GEMINI_MODEL", "GOOGLE_API_KEY") if not os.getenv(name)]
    if missing:
        found.warnings.append(f"EXHIBIT_V2_GEMINI_SCOPE is set, but {' and '.join(missing)} is empty. The local rules answer alone.")
    elif tuple(scope.split("/")) not in places:
        found.warnings.append("EXHIBIT_V2_GEMINI_SCOPE must be the workspace/environment of a source. The local rules answer alone.")
    elif investigator != PLUGIN:
        found.warnings.append(f"Gemini is only used with EXHIBIT_V2_INVESTIGATOR={PLUGIN}.")
    else:
        found.notes.append(f"Gemini may receive check results of {scope}. The key itself was not tried.")


def check(found: Found) -> bool:
    check_basics(found)
    if on("EXHIBIT_V2"):
        check_v2(found)
    else:
        found.notes.append("V2 is off.")
    return found.show()


# --- starting ---


def website() -> str:
    return os.getenv("FRONTEND_ORIGIN", "").rstrip("/") or "http://localhost:3000"


def stop(process) -> None:
    if process.poll() is not None:
        return
    if os.name == "nt":  # the reloader and Next.js have children that would keep the port
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    else:
        process.terminate()
    try:
        process.wait(15)
    except subprocess.TimeoutExpired:
        process.kill()


def wait_for(process, url: str) -> bool:
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    until = time.monotonic() + STARTS_IN
    while process.poll() is None and time.monotonic() < until:
        try:
            with direct.open(url, timeout=3):
                return True
        except OSError:
            time.sleep(0.5)
    return False


def start(build: bool) -> int:
    env, node = dict(os.environ), shutil.which("node")
    server = [sys.executable, "-m", "uvicorn", "app.main:app", "--app-dir", str(BACKEND), "--port", "8000"]
    if on("EXHIBIT_V2"):
        env["NEXT_PUBLIC_EXHIBIT_V2"] = "1"  # the website reads it when it is built, or when the dev server starts
    else:
        server += ["--reload", "--reload-dir", str(BACKEND)]  # not in V2, where a restart ends a running investigation for good
    if build:
        print("Building the website ...", flush=True)
        if subprocess.run([node, str(NEXT), "build"], cwd=FRONTEND, env=env).returncode:
            print("ERROR: the website could not be built. The reason is above.")
            return 1
    running = []
    try:
        print("Starting the backend on http://127.0.0.1:8000 ...", flush=True)
        running.append(subprocess.Popen(server, cwd=ROOT, env=env))
        if not wait_for(running[0], "http://127.0.0.1:8000/ready"):
            print("ERROR: the backend did not start. The reason is above.")
            return 1
        print(f"Starting the website on {website()} ...", flush=True)
        running.append(subprocess.Popen([node, str(NEXT), "start" if build else "dev"], cwd=FRONTEND, env=env))
        while all(process.poll() is None for process in running):
            time.sleep(0.5)
        print("ERROR: the backend or the website stopped, so the other one is stopped too.")
        return 1
    except KeyboardInterrupt:
        return 0
    finally:
        for process in reversed(running):
            stop(process)


# --- a new rehearsal ---


def init(folder: Path) -> int:
    """Everything that a rehearsal needs and nobody may share. Kept outside the repository, so it is never committed."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

    folder = folder.resolve()
    if folder == ROOT or ROOT in folder.parents:
        print("ERROR: choose a folder outside the repository, because these files must never be committed.")
        return 1
    if folder.exists() and any(folder.iterdir()):
        print(f"ERROR: {folder} is not empty. Choose a new folder, so that every rehearsal has its own database and codes.")
        return 1
    folder.mkdir(parents=True, exist_ok=True)
    codes = {name: secrets.token_hex(32) for name in ("PROBE", "TARGET", "EXECUTOR", "PROPOSER", "REVIEWER")}
    key = Ed25519PrivateKey.generate()
    settings = TEMPLATE.read_text(encoding="utf-8").replace("<FOLDER>", folder.as_posix())
    for name, code in codes.items():
        settings = settings.replace(f"<{name}_CODE>", code)
    files = {
        "backend.env": settings.encode(),
        "connector.env": (f"CUSTOMWORKS_V2_TOKEN={codes['PROBE']}\nCUSTOMWORKS_V2_TARGET_TOKEN={codes['TARGET']}\n"
                          f"EXHIBIT_V2_EXECUTOR_TOKEN={codes['EXECUTOR']}\n").encode(),
        "approval-private.pem": key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()),
        "approval-public.pem": key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo),
    }
    for name, content in files.items():
        with os.fdopen(os.open(folder / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
            file.write(content)
    print(f"Wrote {', '.join(files)} to {folder}\n"
          "The sign-in codes of proposer and reviewer are in backend.env, in the line EXHIBIT_REVIEWERS.\n"
          "backend.env and approval-private.pem are for the backend only, connector.env for the connector.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", nargs="?", choices=("start", "check", "init"), default="start")
    parser.add_argument("folder", nargs="?", type=Path, help="for init: a new folder outside the repository")
    parser.add_argument("--env", type=Path)
    parser.add_argument("--build", action="store_true")
    args = parser.parse_args()
    if (args.action == "init") != (args.folder is not None):
        parser.error("init needs a folder, and only init takes one")
    found = Found()
    if not check_programs(found):
        found.show()
        return 1
    if args.action == "init":
        return init(args.folder)
    load(args.env)
    print("Checking the settings ...", flush=True)
    if args.action == "start":
        check_ports(found)
    if not check(found):
        return 1
    if args.action == "check":
        return 0
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    return start(args.build)


if __name__ == "__main__":
    raise SystemExit(main())
