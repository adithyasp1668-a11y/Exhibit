"""Answers questions about one case file, using only the evidence already collected for it."""

from __future__ import annotations

import json
from typing import List

from ..cases import CaseError, NotFound
from ..gemini_client import GeminiClient, GeminiUnavailable
from ..proof_linker import evidence_gap
from ..schemas import AskOut, Incident
from ..store import CaseStore
from ..tools.redact import redact_text


class CopilotUnavailable(CaseError):
    status_code = 503


class CopilotFailed(CaseError):
    status_code = 500


def _known_exhibits(inc: Incident) -> List[str]:
    collected = {ex for entry in inc.tool_log for ex in (entry.exhibits or [])}
    cited = {ex for c in inc.causes for cl in c.claims for ex in (cl.exhibits or [])}
    return sorted(collected | cited)


def _verdict(inc: Incident) -> str:
    if not inc.reviews or inc.status not in ("confirmed", "rejected"):
        return "not reviewed yet"
    review = inc.reviews[0]
    verdict = f"{review.decision} by a human reviewer: {review.reason}"
    if review.corrected_cause:
        actual = review.corrected_cause
        verdict += f" The actual cause was {actual.service} ({actual.cause_type}): {actual.summary}"
    return verdict


def build_prompt(inc: Incident, question: str, known_ids: List[str]) -> str:
    evidence = [{"tool": t.tool, "exhibits": t.exhibits, "summary": t.summary} for t in inc.tool_log if t.kind == "tool"]
    causes = [
        {"rank": c.rank, "service": c.service, "cause_type": c.cause_type, "confidence": c.confidence, "summary": c.summary}
        for c in inc.causes
    ]
    return redact_text(
        f"You are Exhibit's incident copilot. Answer the user's question concisely in plain English, "
        f"citing ONLY verified exhibit IDs from {known_ids or ['(none)']}.\n\n"
        f"Incident: {inc.id} ({inc.alert_name} on {inc.service}): {inc.summary}\n"
        f"Ranked causes: {json.dumps(causes)}\n"
        f"Review of the top cause (this overrides the ranking): {_verdict(inc)}\n"
        f"Evidence collected: {json.dumps(evidence)}\n"
        f"Unknowns: {json.dumps(inc.unknowns)}\n\n"
        f"Question: {question}"
    )


class Copilot:
    def __init__(self, store: CaseStore) -> None:
        self.store = store

    def ask(self, incident_id: str, question: str, provider: str | None = None) -> AskOut:
        inc = self.store.get_incident(incident_id)
        if not inc:
            raise NotFound(f"Incident {incident_id} not found")
        known_ids = _known_exhibits(inc)
        prompt = build_prompt(inc, question, known_ids)
        try:
            from google.genai import types

            client = GeminiClient(provider=provider) if provider else GeminiClient()
            resp = client.generate(
                prompt,
                types.GenerateContentConfig(response_mime_type="application/json", response_schema=AskOut, temperature=0.1),
            )
            out = AskOut.model_validate_json(resp.text or "{}")
            verified = [ex for ex in out.cited_exhibits if ex in known_ids]
            if evidence_gap(out.answer, verified, inc.tool_log):
                return AskOut(answer="", cited_exhibits=verified)
            return AskOut(answer=redact_text(out.answer), cited_exhibits=verified)
        except GeminiUnavailable as exc:
            raise CopilotUnavailable(str(exc)) from exc
        except Exception as exc:
            raise CopilotFailed("The model answer could not be validated.") from exc
