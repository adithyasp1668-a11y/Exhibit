"""Offline development audit. Never rescore an old prediction."""

import argparse
from pathlib import Path
from uuid import uuid4

from intelligence.models import InvestigationInput
from intelligence.reliability import screen

from .phase7b import check, digest, inputs, read_pair, save


def audit(root):
    plan, items = inputs(root)
    records = []
    for key, (folder, data) in items.items():
        pair = read_pair(folder, data)
        if not pair:
            raise ValueError("Complete Phase 7B first")
        previous = next(r for r in pair if r["arm"] == "exibit")
        status = (previous.get("finding") or {}).get("model_status", "missing")
        result = screen(
            InvestigationInput.model_validate(data["job"]), check(data), data["limits"]
        )
        records.append(
            dict(
                run=key,
                packet=plan["inputs"][key]["packet"],
                original_status=status,
                **result,
            )
        )
        print(
            key[:8],
            status,
            "->",
            result["reason"],
            len(result["signals"]),
            "direct candidates",
        )
    out = root / ("phase8-" + uuid4().hex + ".json")
    save(
        out,
        dict(
            plan=digest(root / "plan.json"), mode="offline screen only", records=records
        ),
    )
    print("7 packets screened. No Gemini calls. Original scores unchanged.")
    print("Report", out)
    return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("batch", type=Path)
    audit(parser.parse_args().batch)
