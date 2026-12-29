"""Read the source code behind a service, at one exact commit, from the repository its operator configured.

EXHIBIT_SOURCE_REPOS maps a service to a GitHub repository: `customworks-checkout=owner/repo`. The alert never
chooses the repository. Files are only read. A person has to decide whether the code shown is the cause.
"""
from __future__ import annotations

import base64
import math
import os
import re
import subprocess
import tempfile
from pathlib import PurePosixPath
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

from .redact import redact_text

REPO = re.compile(r"[A-Za-z0-9_-]+/[A-Za-z0-9_][A-Za-z0-9_.-]*")
SHA = re.compile(r"[0-9a-f]{40}")
SUFFIXES = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".py", ".go", ".java"}
SKIP = {"node_modules", "vendor", "dist", "build", "test", "tests", "__tests__", "fixtures", "data", "scripts", "docs"}
MAX_FILES, MAX_BYTES, WINDOW, SNIPPETS, BUDGET_S = 24, 150_000, 24, 3, 20
PROTOCOLS = "https"
COMMON = set("""about after again alert answer answers because before checkout code could customer does error expected failed failure
false from have into returns same service should shop steps still that them then there they this true when with without wrong
const return async await function import require export default null undefined else catch throw json http https""".split())


def repository(service: str) -> Optional[str]:
    for item in os.getenv("EXHIBIT_SOURCE_REPOS", "").split(","):
        name, _, repo = item.strip().partition("=")
        if name == service and REPO.fullmatch(repo):
            return repo
    return None


def _terms(text: str) -> List[str]:
    """Words of the report as they may appear in code: `Idempotency-Key` also gives `idempotencykey`."""
    found = set()
    for word in re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}", text):
        found.add(re.sub(r"[^a-z0-9]", "", word.lower()))
        found.update(part for part in re.split(r"[-_]", word.lower()) if len(part) > 3)
    return sorted(term for term in found - COMMON if len(term) > 3)


def _flat(text: str) -> str:
    return re.sub(r"[^a-z0-9\n]", "", text.lower())


def _candidates(tree: List[str], text: str) -> List[str]:
    """Source files, those whose path is close to the words of the report first."""
    words = {w for w in re.findall(r"[a-z]{4,}", text.lower())}
    stems = words | {w.rstrip("s") for w in words}
    ranked = []
    for path in map(PurePosixPath, tree):
        if path.suffix not in SUFFIXES:
            continue
        if any(part in SKIP or part.startswith(".") for part in path.parts) or ".test." in path.name or ".spec." in path.name:
            continue
        parts = [p.rstrip("s") for p in re.findall(r"[a-z]{4,}", re.sub(r"([a-z])([A-Z])", r"\1 \2", str(path)).lower())]
        ranked.append((-len(stems.intersection(parts)), len(path.parts), str(path)))
    return [path for _, _, path in sorted(ranked)[:MAX_FILES]]


def _snippets(files: Dict[str, str], terms: List[str]) -> List[Tuple[str, int, int]]:
    """The passages where the rarest words of the report come together. At most two of one file."""
    flat = {path: _flat(text).split("\n") for path, text in files.items()}
    weight = {}
    for term in terms:
        uses = sum(any(term in line for line in lines) for lines in flat.values())
        if uses:
            weight[term] = math.log(1 + len(files) / uses)
    scored = []
    for path, lines in flat.items():
        hits = [{t for t in weight if t in line} for line in lines]
        for start in range(0, len(lines), 4):
            seen = set().union(*hits[start:start + WINDOW])
            if len(seen) > 1:
                scored.append((sum(weight[t] for t in seen), sum(map(len, hits[start:start + WINDOW])), path, start))
    chosen: List[Tuple[str, int, int]] = []
    for _, _, path, start in sorted(scored, key=lambda s: (-s[0], -s[1], s[2], s[3])):
        mine = [c for c in chosen if c[0] == path]
        if len(mine) < 2 and all(abs(start + 1 - first) >= WINDOW for _, first, _ in mine):
            chosen.append((path, start + 1, min(start + WINDOW, len(flat[path]))))
        if len(chosen) == SNIPPETS:
            break
    return chosen


def _address(repo: str) -> str:
    return f"https://github.com/{repo}.git"


def _checkout(repo: str, text: str) -> Tuple[str, Dict[str, str]]:
    """The newest commit of the default branch and its likeliest source files.

    git fetches one commit without its large files. GitHub's API would allow 60 requests an hour, shared by a whole host.
    """
    env = {"PATH": os.environ.get("PATH", ""), "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
           "GIT_ALLOW_PROTOCOL": PROTOCOLS, "GIT_NO_LAZY_FETCH": "1"}
    token = os.getenv("EXHIBIT_V2_GITHUB_TOKEN", "").strip()
    if token:  # in the environment, because a command line can be read by others
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.https://github.com/.extraheader",
                   GIT_CONFIG_VALUE_0=f"Authorization: Basic {basic}")
    with tempfile.TemporaryDirectory() as folder:
        def git(*args: str, given: bytes = b"") -> bytes:
            return subprocess.run(["git", *args], cwd=folder, env=env, input=given, capture_output=True, timeout=BUDGET_S, check=True).stdout

        git("clone", "--quiet", "--bare", "--depth", "1", "--single-branch", "--no-tags",
            f"--filter=blob:limit={MAX_BYTES}", _address(repo), ".")
        sha = git("rev-parse", "HEAD").decode().strip()
        if not SHA.fullmatch(sha):
            raise ValueError("Invalid commit")
        tree = {}
        for row in git("ls-tree", "-r", "-z", "HEAD").decode("utf-8", "replace").split("\0"):
            kind, _, path = row.partition("\t")
            if path and kind.split()[0].startswith("100"):  # a normal file, not a link or a submodule
                tree[path] = kind.split()[2]
        paths = _candidates(list(tree), text)
        raw, files = git("cat-file", "--batch", given="".join(f"{tree[path]}\n" for path in paths).encode()), {}
        for path in paths:
            header, _, raw = raw.partition(b"\n")
            if header.endswith(b"missing"):  # too large, so it was not fetched
                continue
            size = int(header.split()[2])
            files[path], raw = raw[:size].decode("utf-8", "replace"), raw[size + 1:]
    return sha, files


def get_source_code(service: str, text: str, exhibit_id: str) -> Dict[str, Any]:
    repo = repository(service)
    if repo is None:
        return {"status": "ok", "exhibit_id": None, "summary": f"No repository is configured for {service}."}
    try:
        sha, files = _checkout(repo, text)
    except (subprocess.SubprocessError, OSError, ValueError, IndexError) as exc:
        why = "it took too long" if isinstance(exc, subprocess.TimeoutExpired) else "check the repository name and the token"
        return {"status": "unavailable", "source": "github", "detail": f"The source code of {service} could not be read: {why}."}

    found = _snippets(files, _terms(text))
    if not found:
        return {"status": "ok", "exhibit_id": None,
                "summary": f"Read {len(files)} files of {repo} at {sha[:7]}. No passage matches the report."}
    snippets = []
    for path, first, last in found:
        # Redact the passage as a whole: a private key spans lines.
        code = redact_text("\n".join(line[:240] for line in files[path].split("\n")[first - 1:last]))
        snippets.append({"path": path, "start": first, "end": last, "code": code,
                         "url": f"https://github.com/{repo}/blob/{sha}/{quote(path)}#L{first}-L{last}"})
    shown = "\n\n".join(f"{s['path']} lines {s['start']}-{s['end']}:\n{s['code']}" for s in snippets)
    return {
        "status": "ok",
        "exhibit_id": exhibit_id,
        "exhibit": {"id": exhibit_id, "type": "code", "title": f"{service} source code", "service": service,
                    "repository": repo, "revision": sha, "files_read": len(files), "snippets": snippets},
        "summary": f"Source of {service} from {repo}, default branch at commit {sha[:7]}. It may differ from what is deployed. "
                   f"Read {len(files)} files. Passages closest to the report:\n{shown}",
    }
