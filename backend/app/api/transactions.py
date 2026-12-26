"""Steps Exhibit took on an action: dry runs, approved commands and recovery checks. Read only."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response

from ..cases import CaseService
from ..schemas import IncompleteTransaction, Transaction, TransactionKind, TransactionStatus
from ..store import CaseStore
from .deps import get_cases, get_store
from .errors import errors

router = APIRouter(prefix="/api", tags=["transactions"])


@router.get("/transactions", response_model=List[Transaction])
def list_transactions(
    response: Response,
    status: Optional[TransactionStatus] = Query(None, description="Only transactions in this status"),
    kind: Optional[TransactionKind] = Query(None, description="Only this kind of step"),
    limit: int = Query(50, ge=1, le=200, description="Page size"),
    offset: int = Query(0, ge=0, description="Matches to skip"),
    store: CaseStore = Depends(get_store),
) -> List[Transaction]:
    """All incidents, newest first. `X-Total-Count` holds the number of matches before paging."""
    rows, total = store.list_transactions(status=status, kind=kind, limit=limit, offset=offset)
    response.headers["X-Total-Count"] = str(total)
    return rows


@router.get("/transactions/incomplete", response_model=List[IncompleteTransaction], responses=errors(404))
def list_incomplete_transactions(
    incident_id: Optional[str] = Query(None, max_length=100, description="Only this incident"),
    cases: CaseService = Depends(get_cases),
) -> List[IncompleteTransaction]:
    """Steps that got stuck, commands whose outcome is unknown, and fixes that no check has confirmed. Newest first."""
    return cases.incomplete_transactions(incident_id)


@router.get("/transactions/{transaction_id}", response_model=Transaction, responses=errors(404))
def get_transaction(transaction_id: int, cases: CaseService = Depends(get_cases)) -> Transaction:
    return cases.transaction(transaction_id)


@router.get("/incidents/{incident_id}/transactions", response_model=List[Transaction], responses=errors(404))
def list_incident_transactions(incident_id: str, cases: CaseService = Depends(get_cases)) -> List[Transaction]:
    """Every step on this incident, oldest first."""
    return cases.transactions(incident_id)
