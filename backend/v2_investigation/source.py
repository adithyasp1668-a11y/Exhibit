"""Read one pinned deployment declaration. No checkout or execution."""

import re
import subprocess
from pathlib import Path

PATH = "integration/customworks/app.yaml"


def source_map(service, sha):
    if service != "customworks" or not re.fullmatch("[0-9a-f]{40}", sha):
        return None
    repo = Path(__file__).resolve().parents[2]
    try:
        blob = subprocess.run(
            ["git", "--no-replace-objects", "cat-file", "blob", f"{sha}:{PATH}"],
            cwd=repo,
            capture_output=True,
            check=True,
            timeout=3,
        ).stdout.decode()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return None
    lines = blob.splitlines()
    hits = [
        n
        for n, line in enumerate(lines)
        if line == "kind: Deployment"
        and lines[n + 1 : n + 2] == ["metadata: {name: customworks}"]
    ]
    if len(hits) != 1:
        return None
    return {
        "repository": "arnavpaniya/Exhibit",
        "revision": sha,
        "path": PATH,
        "start_line": hits[0] + 1,
        "end_line": hits[0] + 2,
        "classification": "source declaration only",
        "service": service,
    }
