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


def public_error(status, message, headers=None):
    from uuid import uuid4
    codes = {400: "bad_request", 401: "unauthorized", 403: "forbidden", 404: "not_found",
             409: "conflict", 422: "invalid_request", 429: "rate_limited", 503: "unavailable"}
    return JSONResponse(status_code=status, headers=headers, content=dict(
        code=codes.get(status, "request_failed"), message=message, detail=message,
        request_id=str(uuid4()), retryable=status == 429 or status >= 500))


async def http_error(request, exc):
    from fastapi.exception_handlers import http_exception_handler
    if request.url.path.startswith(("/api/v1/", "/api/v2/")):
        return public_error(exc.status_code, exc.detail, exc.headers)
    return await http_exception_handler(request, exc)


async def validation_error(request, exc):
    from fastapi.exception_handlers import request_validation_exception_handler
    if request.url.path.startswith("/api/v1/"):
        return public_error(422, "Invalid request fields")
    if request.url.path.startswith("/api/v2/"):
        from ..v2.contract import describe
        return public_error(422, describe(exc.errors()))  # names the fields, never repeats the values
    return await request_validation_exception_handler(request, exc)
