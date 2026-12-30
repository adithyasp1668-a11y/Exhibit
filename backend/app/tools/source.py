"""Read the source code behind a service, at one exact commit, from the repository its operator configured.

EXHIBIT_SOURCE_REPOS maps a service to a GitHub repository: `customworks-checkout=owner/repo`. The alert never
chooses the repository. Files are only read. A person has to decide whether the code shown is the cause.
"""
from __future__ import annotations

import base64
import math
import os
import posixpath
import re
import subprocess
import tempfile
import threading
from pathlib import PurePosixPath
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote

from .redact import mask_keys, redact_text

REPO = re.compile(r"[A-Za-z0-9_-]+/[A-Za-z0-9_][A-Za-z0-9_.-]*")
SHA = re.compile(r"[0-9a-f]{40}")
SUFFIXES = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".py", ".go", ".java"}
SKIP = {"node_modules", "vendor", "dist", "build", "test", "tests", "__tests__", "fixtures", "data", "scripts", "docs"}
MAX_FILES, MAX_BYTES, WINDOW, SNIPPETS, BUDGET_S = 24, 150_000, 24, 3, 10
DEPLOYMENT = {"package.json", "vercel.json", "render.yaml", "render.yml"}  # for the service map, never shown as code
MAX_TOTAL = 20_000_000  # of all source files of a repository
_LATEST: Dict[str, Tuple[str, Dict[str, str]]] = {}
_LOCK = threading.Lock()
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


def repositories() -> Dict[str, str]:
    """The repository behind each service, as the operator set it."""
    names = [item.strip().partition("=")[0] for item in os.getenv("EXHIBIT_SOURCE_REPOS", "").split(",") if item.strip()]
    return {name: repo for name in names for repo in [repository(name)] if repo}


def _is_source(path: PurePosixPath) -> bool:
    return ((path.suffix in SUFFIXES or path.name in DEPLOYMENT) and not any(part in SKIP or part.startswith(".") for part in path.parts)
            and ".test." not in path.name and ".spec." not in path.name)


def _candidates(tree: List[str], text: str) -> List[str]:
    """Source files, those whose path is close to the words of the report first."""
    words = {w for w in re.findall(r"[a-z]{4,}", text.lower())}
    stems = words | {w.rstrip("s") for w in words}
    ranked = []
    for path in map(PurePosixPath, tree):
        if path.name in DEPLOYMENT:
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
    rule = _imported(files, flat, weight, chosen[:2])
    return [*chosen[:SNIPPETS - 1], rule] if rule and rule[0] not in {path for path, _, _ in chosen[:2]} else chosen


def _imported(files: Dict[str, str], flat: Dict[str, List[str]], weight: Dict[str, float],
              shown: List[Tuple[str, int, int]]) -> Optional[Tuple[str, int, int]]:
    """The passage behind a name that the best passages use, such as the rule of a check. From a local JavaScript import."""
    best = None
    for path, first, last in shown:
        passage = "\n".join(files[path].split("\n")[first - 1:last])
        for line in files[path].split("\n"):
            found = re.search(r"""(?:require\(|from\s+)['"](\.[^'"]+)['"]""", line)
            if not found or not any(re.search(rf"\b{name}\b", passage.replace(line, "")) for name in re.findall(r"[A-Za-z_$][\w$]{3,}", line.split(found[0])[0])
                                    if name not in ("const", "import")):
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(path), found[1]))
            target = next((t for t in (target, *(target + end for end in (".js", ".ts", ".tsx"))) if t in flat), None)
            if target is None:
                continue
            values = [sum(weight[t] for t in weight if t in row) for row in flat[target]]
            peak = max(range(len(values)), key=values.__getitem__)
            score = values[peak] / math.sqrt(len(values))  # a word means more in a short file
            if score and (best is None or score > best[0]):
                start = max(1, peak + 1 - WINDOW // 2)
                best = score, (target, start, min(start + WINDOW - 1, len(flat[target])))
    return best[1] if best else None


def _address(repo: str) -> str:
    return f"https://github.com/{repo}.git"


def _git(folder: str, *args: str, given: bytes = b"", public: bool = False) -> bytes:
    env = {"PATH": os.environ.get("PATH", ""), "GIT_TERMINAL_PROMPT": "0", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
           "GIT_ALLOW_PROTOCOL": PROTOCOLS, "GIT_NO_LAZY_FETCH": "1"}
    if os.name == "nt":
        env.update({k: os.environ[k] for k in ("SYSTEMROOT", "TEMP", "TMP") if k in os.environ})
    token = "" if public else os.getenv("EXHIBIT_V2_GITHUB_TOKEN", "").strip()
    if token:  # in the environment, because a command line can be read by others
        basic = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="http.https://github.com/.extraheader",
                   GIT_CONFIG_VALUE_0=f"Authorization: Basic {basic}")
    return subprocess.run(["git", *args], cwd=folder, env=env, input=given, capture_output=True, timeout=BUDGET_S, check=True).stdout


def _read(repo: str, public: bool = False) -> Tuple[str, Dict[str, str]]:
    """The newest commit of the default branch and all its source files. A commit never changes, so it is read once."""
    with tempfile.TemporaryDirectory() as folder:
        newest = _git(folder, "ls-remote", _address(repo), "HEAD", public=public).decode().split()[0]
        known = _LATEST.get(repo)
        if known and known[0] == newest:
            return known
        _git(folder, "clone", "--quiet", "--bare", "--depth", "1", "--single-branch", "--no-tags",
             "--filter=blob:none", _address(repo), ".", public=public)  # the names of the files, without their contents
        sha = _git(folder, "rev-parse", "HEAD", public=public).decode().strip()
        if not SHA.fullmatch(sha):
            raise ValueError("Invalid commit")
        tree = {}
        for row in _git(folder, "ls-tree", "-r", "-z", "HEAD", public=public).decode("utf-8", "replace").split("\0"):
            kind, _, path = row.partition("\t")
            if path and kind.split()[0].startswith("100") and _is_source(PurePosixPath(path)):  # no link, no submodule
                tree[path] = kind.split()[2]
        if tree:  # now the source files only, because a repository can be full of pictures
            _git(folder, "-c", "fetch.negotiationAlgorithm=noop", "fetch", "--quiet", "--no-tags", "--no-write-fetch-head", "--depth", "1",
                 f"--filter=blob:limit={MAX_BYTES}", "--stdin", "origin", given="".join(f"{blob}\n" for blob in tree.values()).encode(), public=public)
        sizes = _git(folder, "cat-file", "--batch-check", given="".join(f"{blob}\n" for blob in tree.values()).encode(), public=public).decode().split("\n")
        total = 0
        for path, row in zip(list(tree), sizes):
            size = int(row.split()[2]) if row.count(" ") == 2 else 0  # a file that is too large is missing here
            if not 0 < size <= MAX_BYTES or total + size > MAX_TOTAL:
                del tree[path]
            else:
                total += size
        raw, files = _git(folder, "cat-file", "--batch", given="".join(f"{blob}\n" for blob in tree.values()).encode(), public=public), {}
        at = 0
        for path in tree:
            end = raw.index(b"\n", at)
            header, at = raw[at:end], end + 1
            size = int(header.split()[2])
            files[path], at = raw[at:at + size].decode("utf-8", "replace"), at + size + 1
    _LATEST[repo] = sha, files
    return sha, files


def snapshot(repo: str) -> Tuple[str, Dict[str, str]]:
    """The newest commit and all its source and deployment files."""
    with _LOCK:
        try:
            return _read(repo)
        except (subprocess.SubprocessError, OSError, ValueError, IndexError):  # GitHub stalls now and then
            return _read(repo)


def _checkout(repo: str, text: str) -> Tuple[str, Dict[str, str]]:
    """The newest commit and its likeliest source files.

    git fetches one commit without its large files. GitHub's API would allow 60 requests an hour, shared by a whole host.
    """
    sha, files = snapshot(repo)
    return sha, {path: files[path] for path in _candidates(list(files), text)}


def get_source_code(service: str, text: str, exhibit_id: str) -> Dict[str, Any]:
    repo = repository(service)
    if repo is None:
        return {"status": "ok", "exhibit_id": None, "summary": f"No repository is configured for {service}."}
    try:
        sha, files = _checkout(repo, text)
    except (subprocess.SubprocessError, OSError, ValueError, IndexError) as exc:
        why = "it took too long" if isinstance(exc, subprocess.TimeoutExpired) else "check the repository name and the token"
        return {"status": "unavailable", "source": "github", "detail": f"The source code of {service} could not be read: {why}."}

    return passages(service, text, exhibit_id, repo, sha, files)


def passages(service, text, exhibit_id, repo, sha, files):
    found = _snippets(files, _terms(text))
    if not found:
        return {"status": "ok", "exhibit_id": None,
                "summary": f"Read {len(files)} files of {repo} at {sha[:7]}. No passage matches the report."}
    snippets = []
    for path, first, last in found:
        code = redact_text("\n".join(line[:240] for line in mask_keys(files[path]).split("\n")[first - 1:last]))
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
