"""Independent, tool-free HolmesGPT replay of a completed 7B batch."""

import argparse
import json
import os
import re
import subprocess
import time
from collections import Counter
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv

from intelligence import quota
from intelligence.models import Proposal

from .holmes_review import review
from .phase7b import check, digest, inputs, load, read_pair, save

TAG = "exibit-holmes:0.50.0"


def invoke(image, request):
    name = "exibit-" + uuid4().hex
    cmd = [
        "docker",
        "run",
        "--rm",
        "-i",
        "--name",
        name,
        "--read-only",
        "--tmpfs",
        "/tmp:rw,size=256m",
        "--cap-drop",
        "ALL",
        "--security-opt=no-new-privileges",
    ]
    if request.get("probe"):
        cmd += ["--network", "none"]
    try:
        result = subprocess.run(
            cmd + [image],
            input=json.dumps(request).encode(),
            capture_output=True,
            timeout=90,
            check=True,
        )
        return json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, timeout=15)
        return {"error": "timeout"}
    except (ValueError, subprocess.CalledProcessError):
        return {"error": "container"}


def probe():
    image = subprocess.check_output(
        ["docker", "image", "inspect", "--format", "{{.Id}}", TAG], text=True
    ).strip()
    if not re.fullmatch("sha256:[0-9a-f]{64}", image) or invoke(
        image, {"probe": True}
    ) != {"version": "0.50.0", "tools": 0}:
        raise ValueError("Offline container probe failed. Check Docker and rebuild.")
    print("HolmesGPT 0.50.0 ready, zero tools.", image)
    return image


def parse(reply, data):
    if not isinstance(reply, dict) or "error" in reply:
        return dict(status="timeout" if reply == {"error": "timeout"} else "error")
    try:
        if reply.get("steps") != 1:
            raise ValueError()
        text = reply["text"].strip()
        if text.startswith("```json\n") and text.endswith("```"):
            text = text[8:-3].strip()
        p = Proposal.model_validate_json(text, strict=True)
        ids = {e.evidence_id: e.service for e in check(data) if e.status == "ok"}
        if (
            p.checks
            or p.unknown == bool(p.candidates)
            or any(ids.get(i) != h.service for h in p.candidates for i in h.citations)
        ):
            raise ValueError()
        return dict(status="ok", answer=p.model_dump(mode="json"))
    except (ValueError, KeyError, AttributeError, TypeError):
        return dict(status="invalid_output")


def recorded(root):
    plan, items = inputs(root)
    if digest(root / "operator.json") != plan["operator_digest"]:
        raise ValueError("Changed labels")
    folder = root / "holmes7c"
    responses = {}
    images = set()
    stats = Counter()
    for key, (directory, data) in items.items():
        pair = read_pair(directory, data)
        if not pair:
            raise ValueError("Finish 7B first")
        for r in pair:
            stats[
                (r["arm"], (r.get("finding") or {}).get("model_status", "missing"))
            ] += 1
        path = folder / (key + ".json")
        if path.exists():
            row = load(path)
            if (
                row["packet_digest"] != plan["inputs"][key]["packet"]
                or row["model"] != plan["model"]
                or row["plan"] != digest(root / "plan.json")
            ):
                raise ValueError("Changed comparison")
            images.add(row["image"])
            responses[key] = row
    if len(images) > 1:
        raise ValueError("Mixed images")
    return plan, items, folder, responses, images, stats


def main(action, root, count=1):
    if action == "probe":
        return probe()
    plan, items, folder, responses, images, stats = recorded(root)
    print("7 verified pairs.", dict(stats))
    print(len(responses), "of 7 HolmesGPT attempts saved.")
    pending = [k for k in items if k not in responses]
    if action == "audit":
        return
    if action == "score":
        if pending:
            raise ValueError("Complete all seven HolmesGPT attempts first.")
        path = folder / ("answers-" + uuid4().hex + ".json")
        save(
            path,
            dict(
                version="0.50.0 " + next(iter(images)),
                model=plan["model"],
                access="Frozen packets only, zero tools",
                budget="One turn per packet, 90s container timeout",
                differences="Holmes SDK system prompt, manual JSON parsing, later replay, cold container timing",
                responses=responses,
            ),
        )
        out = review(root, path)
        rows = load(out)["trials"]
        for r in rows:
            print(r["case"], r["status"], "PASS" if r["passed"] else "MISS")
        print("Top 1", sum(bool(r["top1"]) for r in rows), "/ 5")
        return out
    if not pending:
        return
    load_dotenv(Path.cwd() / ".env")
    model = plan["model"]
    secret = os.getenv("GOOGLE_API_KEY")
    if (
        not secret
        or os.getenv("GEMINI_MODEL") != model
        or not re.fullmatch("gemini-[a-zA-Z0-9.-]+", model)
    ):
        raise ValueError("Check .env key and batch model")
    image = probe()
    if images and image not in images:
        raise ValueError("Image changed since first attempt")
    folder.mkdir(exist_ok=True)
    for key in pending[:count]:
        packet = root / "packets" / (key + ".json")
        payload = packet.read_text(encoding="utf8")
        if digest(packet) != plan["inputs"][key]["packet"]:
            raise ValueError("Packet changed")
        lock = folder / (key + ".lock")
        lock.touch(exist_ok=False)
        try:
            quota.reserve()
        except quota.Blocked:
            lock.unlink()
            raise
        start = time.monotonic()
        reply = invoke(image, dict(model=model, key=secret, payload=payload))
        row = dict(
            **parse(reply, items[key][1]),
            usage={
                k: reply.get(k)
                for k in (
                    "input_tokens",
                    "output_tokens",
                    "steps",
                    "rate_limit_retries",
                )
            }
            if isinstance(reply, dict)
            else {},
            elapsed_ms=round((time.monotonic() - start) * 1000),
            model=model,
            image=image,
            plan=digest(root / "plan.json"),
            packet_digest=plan["inputs"][key]["packet"],
        )
        save(folder / (key + ".json"), row)
        lock.unlink()
        responses[key] = row
        print(len(responses), "of 7 saved.", row["status"])
        if row["status"] != "ok":
            break


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["audit", "probe", "run", "score"])
    parser.add_argument("batch", type=Path, nargs="?")
    parser.add_argument("--count", type=int, choices=range(1, 8), default=1)
    args = parser.parse_args()
    if args.action != "probe" and not args.batch:
        parser.error("Batch path required")
    try:
        main(args.action, args.batch, args.count)
    except (ValueError, OSError, quota.Blocked, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc)) from None
