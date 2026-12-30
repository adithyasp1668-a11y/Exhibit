"""Resolve one service at investigation time. Browsers and alert text never supply repositories."""
import json
import os
import re
import subprocess
from pathlib import PurePosixPath

import yaml

from . import source
from ..v2 import github_map


def practice_replay(service):
    return service == "customworks-header-lab" and bool(os.getenv("EXHIBIT_SIMULATOR_URL"))


def weakens_guard(signal, suggestion):
    """Suppress advice to remove a required checkout safety check."""
    return "IDEMPOTENCY" in signal and bool(re.search(
        r"\b(optional|disable|remove|bypass|omit|skip|relax|turn off|no longer require|without requiring)\b",
        suggestion, re.I))


def configured(apps, workspace):
    # A connected installation can narrow the AI allowlist, never expand it.
    allowed = {repo.lower(): repo for repo in source.repositories().values()}
    if not allowed:
        return []
    binding = apps.binding(workspace)
    connected = ([r["full_name"] for r in json.loads(binding["repositories"])] if binding
                 else github_map.repositories(workspace))
    if binding or connected:
        return [allowed[r.lower()] for r in connected if r.lower() in allowed][:4]
    return list(allowed.values())[:4]


def lookup(service, report, exhibit_id, repos):
    """Use the same discovery logic as Service map. Keep unrelated services out of the prompt."""
    if not repos:
        return None
    try:
        replay = practice_replay(service)
        if replay:
            repos = [r for r in repos if r.lower() == "arnavpaniya/customworks"]
            if not repos:
                return None
        snapshots = []
        for repo in repos:
            if not source.REPO.fullmatch(repo):
                return None
            with source._LOCK:
                sha, files = source._read(repo, public=True)
            snapshots.append((repo, sha, {PurePosixPath(k): v for k, v in files.items()}))
        roots = {}
        services = github_map.discover(snapshots, source_roots=roots)
        target = "backend" if replay else service
        matches = [s for s in services if s.get("repository") and target in (s["label"], s["id"])]
        if not matches:
            return None
        if len(matches) != 1 or matches[0]["id"] not in roots:
            return {"status": "ok", "summary": "Ambiguous service map. No source attached."}
        entry = matches[0]
        repo, sha = entry["repository"], entry["revision"]
        root = roots[entry["id"]]
        files = next(files for name, _, files in snapshots if name == repo)
        children = {roots[s["id"]] for s in services if s.get("repository") == repo
                    and s["id"] in roots and root in roots[s["id"]].parents}
        scoped = {str(p): text for p, text in files.items() if root in p.parents and children.isdisjoint(p.parents)}
        selected = {p: scoped[p] for p in source._candidates(list(scoped), report)}
        return source.passages(service, report, exhibit_id, repo, sha, selected)
    except (OSError, subprocess.SubprocessError, ValueError, IndexError, TypeError, KeyError, yaml.YAMLError, RecursionError):
        return {"status": "ok", "summary": "Public source lookup was unavailable. No code was used."}


def correlate(record, report, evidence):
    """Match literal response codes, not general keyword overlap. Never execute repository code."""
    occurrences = {}
    for part in record["snippets"]:
        for offset, line in enumerate(part["code"].splitlines()):
            for symbol in re.findall(r"""\bcode\s*:\s*['"]([A-Z][A-Z_0-9]{4,80})['"]""", line):
                occurrences.setdefault(symbol, set()).add((part["path"], part["start"] + offset))
    matches = []
    for symbol, sites in occurrences.items():
        if len(sites) != 1:
            continue
        token = re.compile(r"\b" + symbol + r"\b")
        runtime = [r["exhibit_id"] for r in evidence if r["tool"] in ("get_logs", "get_traces")
                   and r["args"].get("service") == record["service"] and r["exhibit_id"]
                   and r["status"] == "ok" and token.search(r["result"])
                   and (not practice_replay(record["service"]) or "commit=" + record["revision"] in r["result"])]
        if runtime or token.search(report):
            path, line = next(iter(sites))
            matches.append(dict(path=path, line=line, signal=symbol, runtime=runtime))
    return matches[0] if len(matches) == 1 else None
