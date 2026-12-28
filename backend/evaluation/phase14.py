"""Verify the four public handoff schemas without contacting Gemini."""

import argparse
import json
from pathlib import Path
from intelligence.handoff import Evidence, Finding, InvestigationInput, Progress


def verify(folder):
    for model in (InvestigationInput, Evidence, Finding, Progress):
        path = folder / (model.__name__ + ".schema.json")
        if json.loads(path.read_text(encoding="utf8")) != model.model_json_schema():
            raise ValueError(f"Schema drift in {path}")
        print(model.__name__, "OK")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--schemas", type=Path, default=Path(__file__).resolve().parents[1] / "intelligence" / "schemas"
    )
    verify(parser.parse_args().schemas)
    print("4 schemas match. Offline only. No live integration claim.")
