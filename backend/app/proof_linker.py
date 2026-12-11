from __future__ import annotations

from typing import List, Set, Tuple

from .schemas import Cause, Claim, GeminiDiagnosisOut


def link_proofs(
    diagnosis: GeminiDiagnosisOut,
    known_exhibits: Set[str],
    unavailable_sources: List[str],
) -> Tuple[List[Cause], List[str]]:
    """
    Validate every exhibit ID cited by Gemini.
    - Drop citations that do not exist in `known_exhibits`.
    - Label claims with >=1 verified exhibit as 'supported', others as 'hypothesis'.
    - Cap confidence at 0.65 if any telemetry source was unavailable.
    """
    confidence_cap = 0.65 if unavailable_sources else 1.0
    linked_causes: List[Cause] = []

    for c in sorted(diagnosis.causes, key=lambda x: x.rank)[:3]:
        linked_claims: List[Claim] = []
        for cl in c.claims:
            verified = [ex for ex in cl.exhibits if ex in known_exhibits]
            status = "supported" if verified else "hypothesis"
            linked_claims.append(
                Claim(text=cl.text, exhibits=verified, status=status)
            )
        conf = round(min(max(float(c.confidence), 0.0), confidence_cap), 2)
        linked_causes.append(
            Cause(
                rank=c.rank,
                service=c.service,
                cause_type=c.cause_type,
                summary=c.summary,
                confidence=conf,
                claims=linked_claims,
            )
        )

    unknowns = list(diagnosis.unknowns)
    for src in unavailable_sources:
        note = f"Telemetry source unavailable during investigation: {src}"
        if note not in unknowns:
            unknowns.append(note)

    return linked_causes, unknowns
