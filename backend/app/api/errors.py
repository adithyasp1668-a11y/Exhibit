"""One error shape for the whole API: `{"detail": ...}` with the status the rule asks for."""

from __future__ import annotations

from typing import Any, Dict, Union

from fastapi import Request
from fastapi.responses import JSONResponse

from ..cases import CaseError
from ..schemas import ErrorOut
from ..store import StoreUnavailable

_MEANING = {
    400: "The request is understood but refused",
    401: "No valid reviewer token",
    403: "This reviewer may not take this step",
    404: "Not found",
    409: "The case or action is in a state that does not allow this step",
    500: "The model answer could not be used",
    503: "A required part of the backend is not configured or not available",
}


async def case_error(_: Request, exc: CaseError) -> JSONResponse:
    return JSONResponse(status_code=exc.status_code, content={"detail": str(exc)})


async def store_unavailable(_: Request, exc: StoreUnavailable) -> JSONResponse:
    return JSONResponse(status_code=503, content={"detail": str(exc)})


def errors(*codes: int) -> Dict[Union[int, str], Dict[str, Any]]:
    """The `responses=` entry that documents these failures in OpenAPI."""
    return {code: {"model": ErrorOut, "description": _MEANING[code]} for code in codes}


REVIEWER_ERRORS = (401, 503)
