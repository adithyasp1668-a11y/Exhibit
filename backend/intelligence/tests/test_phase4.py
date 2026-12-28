import asyncio
import json

from evaluation.phase3 import trial
from evaluation.phase4 import build, collect
from evaluation.retry_case import replay
from evaluation.suite import suite
from intelligence import engine
from intelligence.models import Proposal


def setup_provider(monkeypatch):
    monkeypatch.setenv("GOOGLE_API_KEY", "private-test")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-test")

    async def provider(model, payload, usage):
        rows = json.loads(payload)["observations"]
        candidates = [
            dict(
                service=r["service"],
                fault_type="operation_rejected",
                citations=[r["evidence_id"]],
            )
            for r in rows
            if r["query"] == "rejected_before_dispatch"
        ]
        return Proposal(unknown=not candidates, candidates=candidates, checks=[])

    monkeypatch.setattr(engine, "gemini", provider)


def test_comparisons(tmp_path, monkeypatch):
    setup_provider(monkeypatch)
    asyncio.run(suite(tmp_path / "comparison", "gemini-test"))
    entries, errors = collect(tmp_path)
    assert not errors and len(entries) == 6
    assert all(
        len(c["graph"]["failed_paths"]) == 1
        for c in entries
        if c["run"].endswith("rejection")
    )
    assert all(
        "shippingservice" not in str(c["graph"])
        for c in entries
        if c["run"].endswith("missing")
    )
    out = build(tmp_path)
    assert len(json.loads((out / "graphs.json").read_text())) == 6
    assert "private-test" not in (out / "index.html").read_text(encoding="utf8")


def test_linked(tmp_path, monkeypatch):
    setup_provider(monkeypatch)
    root = tmp_path / "original"
    asyncio.run(trial(root, "gemini-test", "rejection", "ai"))
    asyncio.run(replay(root, "rejection", True))
    entries, errors = collect(tmp_path)
    assert not errors and {x["kind"] for x in entries} == {"Replay", "Original"}
    assert entries[0]["graph"] == entries[1]["graph"]
    p = next(tmp_path.glob("retry-*/attempt.json"))
    p.write_text(json.dumps({"input_fingerprint": "unknown"}))
    assert len(collect(tmp_path)[1]) == 1


def test_hidden(tmp_path, monkeypatch):
    setup_provider(monkeypatch)
    asyncio.run(trial(tmp_path / "ambiguous", "gemini-test", "ambiguous", "ai"))
    entries, errors = collect(tmp_path)
    assert not errors and not entries[0]["graph"]["edges"]
    assert all(r["http"] is None for r in entries[0]["rows"])


def test_escape(tmp_path, monkeypatch):
    setup_provider(monkeypatch)
    root = tmp_path / "x"
    asyncio.run(trial(root, "gemini-test", "rejection", "ai"))
    p = root / "finding.json"
    data = json.loads(p.read_text())
    data["summary"] = "</script><script>alert(1)</script>"
    p.write_text(json.dumps(data))
    html = (build(tmp_path) / "index.html").read_text(encoding="utf8")
    assert data["summary"] not in html
    data["critical_ids"] = ["00000000-0000-0000-0000-000000000000"]
    p.write_text(json.dumps(data))
    assert not collect(tmp_path)[0]
