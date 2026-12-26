from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter

from ..services.evaluation import latest_evaluation

router = APIRouter(prefix="/api/eval", tags=["evaluation"])


@router.get("/latest")
def get_latest_evaluation() -> Dict[str, Any]:
    return latest_evaluation()
