"""Read a bounded, commit-pinned snapshot of configured GitHub repositories."""
import base64
import json
import os
import re
from hashlib import sha256
from pathlib import PurePosixPath
from time import monotonic

import httpx
import yaml

from ..tools import source

REPO = r"[A-Za-z0-9_-]+/[A-Za-z0-9_][A-Za-z0-9_.-]*"
CONFIG = {"package.json", "vercel.json", "render.yaml", "render.yml"}
SOURCE = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".py"}
SDK = {
    "razorpay": ("Razorpay", "Payments"), "firebase": ("Firebase", "External service"),
    "firebase-admin": ("Firebase", "External service"), "pg": ("PostgreSQL", "Database"),
    "cloudinary": ("Cloudinary", "Media storage"), "nodemailer": ("Email transport", "Email"),
    "redis": ("Redis", "Cache"), "ioredis": ("Redis", "Cache"),
}
IMPORT = re.compile(r"""(?:from\s+|import\s+|require\(\s*)['"]?(razorpay|firebase-admin|firebase|ioredis|redis|pg|cloudinary|nodemailer)(?=[/'"\s]|$)""")
HOST = re.compile(r"https?://([a-z0-9-]+\.onrender\.com)(?=[/:?#\s'\"]|$)", re.I)


# A Next.js rewrite may point to a hosted API without a deployment manifest.
API_DEFAULT = re.compile(
    r"""process\.env\.(?:NEXT_PUBLIC_)?API_(?:URL|BASE_URL)\s*\|\|\s*["']https?://([a-z0-9-]+\.onrender\.com)(?=[/"'])""",
    re.I,
)


def repositories(workspace):
    entries = (item.strip().partition(":") for item in os.getenv("EXHIBIT_V2_GITHUB_REPOS", "").split(","))
    return list(dict.fromkeys(repo for owner, sep, repo in entries
                              if sep and owner == workspace and re.fullmatch(REPO, repo)))[:4]


def object_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-f0-9]{40}", value):
        raise ValueError("Invalid GitHub object ID")
    return value


def snapshot(client, repo, deadline):
    def get(path, **params):
        if monotonic() >= deadline:
            raise ValueError("GitHub scan exceeded its time budget")
        return client.get(f"/repos/{repo}/{path}", params=params).raise_for_status().json()

    head = get("commits", per_page=1)[0]
    sha = object_id(head["sha"])
    tree = get("git/trees/" + object_id(head["commit"]["tree"]["sha"]), recursive=1)
    candidates = []
    for row in tree["tree"]:
        path = PurePosixPath(row["path"])
        if row.get("mode") not in ("100644", "100755") or any(
            part.startswith(".") or part in {"node_modules", "vendor", "dist", "build", "tests", "fixtures"}
            for part in path.parts
        ):
            continue
        if path.name in CONFIG or path.suffix in SOURCE:
            candidates.append((path, row))
    candidates.sort(key=lambda entry: (entry[0].name not in CONFIG, len(entry[0].parts), str(entry[0])))
    files = {}
    partial = bool(tree.get("truncated")) or len(candidates) > 40
    for path, row in candidates[:40]:
        if not 0 <= row.get("size", -1) <= 64_000 or monotonic() >= deadline:
            partial = True
            continue
        blob = get("git/blobs/" + object_id(row["sha"]))
        try:
            files[path] = base64.b64decode(blob["content"]).decode("utf-8")
        except ValueError:
            partial = True
    return sha, files, partial


def discover(snapshots, *, source_roots=None):
    services, roots, hosts = {}, {}, {}

    def add(key, label, kind, provider, repo=None, sha=None):
        if key not in services:
            identity = sha256(repr(key).encode()).hexdigest()[:24]
            services[key] = dict(id=f"git-{identity}", label=label.strip()[:100] or "Unnamed service",
                                 kind=kind, provider=provider, calls=[])
            if repo:
                services[key].update(repository=repo, revision=sha)
        return services[key]

    def connect(source, target):
        if target is not source and target["id"] not in source["calls"]:
            source["calls"].append(target["id"])

    for repo, sha, files in snapshots:
        for path, text in sorted(files.items()):
            if path.name.startswith("render."):
                config = yaml.safe_load(text)
                rows = config.get("services") if isinstance(config, dict) else None
                entries = [r for r in rows if isinstance(r, dict) and isinstance(r.get("name"), str)] if isinstance(rows, list) else []
                for row in entries:
                    name = row["name"]
                    service = add((repo, "render", name), name, "Backend", "Render", repo, sha)
                    hosts.setdefault(name.lower() + ".onrender.com", []).append(service)
                    root = row.get("rootDir", ".")
                    if isinstance(root, str):
                        roots[repo, path.parent / root] = service
                for row in entries:
                    source = services[repo, "render", row["name"]]
                    env = row.get("envVars")
                    for var in env if isinstance(env, list) else []:
                        if not isinstance(var, dict):
                            continue
                        for field, kind in (("fromService", "Service"), ("fromDatabase", "Database")):
                            link = var.get(field)
                            if isinstance(link, dict) and isinstance(link.get("name"), str):
                                name = link["name"]
                                connect(source, add((repo, "render", name), name, kind, "Render"))
        for path, text in sorted(files.items()):
            key = (repo, path.parent)
            if key in roots:
                continue
            if path.name == "vercel.json":
                kind, provider = "Frontend", "Vercel"
            elif path.name == "package.json":
                try:
                    package = json.loads(text)
                except ValueError:
                    continue
                deps = package.get("dependencies") if isinstance(package, dict) else None
                if not isinstance(deps, dict):
                    continue
                if {"next", "vite", "react"} & deps.keys():
                    kind, provider = "Frontend", "Hosting unknown"
                elif {"express", "fastify", "@nestjs/core"} & deps.keys():
                    kind, provider = "Backend", "Hosting unknown"
                else:
                    continue
            else:
                continue
            roots[key] = add(key, path.parent.name or repo.split("/")[-1], kind, provider, repo, sha)

    for repo, _, files in snapshots:
        for path, text in files.items():
            if path.suffix not in SOURCE and path.name not in {"vercel.json", "package.json"}:
                continue
            source = next((roots[repo, parent] for parent in path.parents if (repo, parent) in roots), None)
            if source is None:
                continue
            if path.name == "package.json":
                try:
                    package = json.loads(text)
                except ValueError:
                    continue
                deps = package.get("dependencies") if isinstance(package, dict) else None
                for name in deps if isinstance(deps, dict) else ():
                    if name in SDK:
                        label, kind = SDK[name]
                        connect(source, add(("provider", label), label, kind, label))
                continue
            for host in API_DEFAULT.findall(text):
                if not hosts.get(host.lower()):
                    target = add(("endpoint", host.lower()), host.lower(), "API endpoint", "Render")
                    connect(source, target)
            for host in HOST.findall(text):
                targets = hosts.get(host.lower(), [])
                if len(targets) == 1:
                    connect(source, targets[0])
            for package in IMPORT.findall(text):
                label, kind = SDK[package]
                connect(source, add(("provider", label), label, kind, label))
    if len(services) > 200:
        raise ValueError("GitHub scan found more than 200 services")
    if source_roots is not None:
        source_roots.update({entry["id"]: path for (_, path), entry in roots.items()})
    return list(services.values())


def joined(services):
    """The one API address that the frontends of a repository call is taken to be its one backend."""
    for repo in {row["repository"] for row in services if row.get("repository")}:
        mine = [row for row in services if row.get("repository") == repo]
        backends = [row for row in mine if row["kind"] == "Backend"]
        called = {target for row in mine if row["kind"] == "Frontend" for target in row["calls"]}
        endpoints = [row for row in services if row["kind"] == "API endpoint" and row["id"] in called]
        if len(backends) != 1 or len(endpoints) != 1:
            continue
        backend, endpoint = backends[0], endpoints[0]
        backend["provider"] = endpoint["provider"]
        services = [row for row in services if row is not endpoint]
        for row in services:
            row["calls"] = list(dict.fromkeys(backend["id"] if target == endpoint["id"] else target for target in row["calls"]))
    return services


def scan_with_git(repos):
    """Without a GitHub App: the repositories that investigations read anyway."""
    snapshots = []
    for repo in repos:
        sha, files = source.snapshot(repo)
        snapshots.append((repo, sha, {PurePosixPath(path): text for path, text in files.items()}))
    return {"environment": "GitHub default branches", "services": joined(discover(snapshots)), "partial": False}


def scan(repos, *, token=None):
    if token is None:
        token = os.getenv("EXHIBIT_V2_GITHUB_TOKEN", "").strip()
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2026-03-10"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    deadline = monotonic() + 18
    with httpx.Client(base_url="https://api.github.com", headers=headers, timeout=5,
                      follow_redirects=False, trust_env=False) as client:
        snapshots = [(repo, *snapshot(client, repo, deadline)) for repo in repos]
    return {
        "environment": "GitHub default branches",
        "services": discover([(repo, sha, files) for repo, sha, files, _ in snapshots]),
        "partial": any(partial for _, _, _, partial in snapshots),
    }
