"""Review each capture against earlier observations in one or more saved batches."""

import argparse
from pathlib import Path
from uuid import uuid4
from intelligence.history import signature, matches
from intelligence.models import InvestigationInput
from .phase7b import inputs, check, save
from .phase9 import project


def review(root, previous=()):
    archive = {}
    for folder in [*previous, root]:
        _, items = inputs(folder)
        for key, (directory, data) in items.items():
            rows = check(data)
            archive[key] = signature(
                InvestigationInput.model_validate(data["job"]),
                rows,
                data["limits"],
                project(directory / "journal.jsonl", rows),
            )
    records = []
    for key in items:
        found = matches(archive[key], archive.values())
        records.append(dict(run=key, matches=found))
        print(key[:8], len(found), "earlier matches")
    out = root / ("history-" + uuid4().hex + ".json")
    save(
        out,
        dict(
            mode="Advisory only. Similarity does not establish causation.",
            records=records,
        ),
    )
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("batch", type=Path)
    p.add_argument("previous", nargs="*", type=Path)
    args = p.parse_args()
    print(review(args.batch, args.previous))
