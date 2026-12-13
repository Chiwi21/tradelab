from __future__ import annotations

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.access import ensure_operation_access
from app.database import get_db
from app.dependencies import get_budget_service
from app.flash import flash
from app.models import Operation, User
from app.security import require_admin, require_login
from app.services.budget_service import BudgetService
from app.services.errors import DomainError, ValidationError

router = APIRouter(tags=["presupuestos"])


def _operation(db: Session, operation_id: int, user: User) -> Operation:
    operation = db.get(Operation, operation_id)
    if operation is None:
        raise HTTPException(status_code=404, detail="Operación no encontrada.")
    ensure_operation_access(operation, user)
    return operation


def _message(exc: DomainError) -> str:
    if isinstance(exc, ValidationError) and exc.errors:
        return exc.errors[0]
    return str(exc)


@router.post("/operations/{operation_id}/budget/submit")
def submit_budget(
    request: Request,
    operation_id: int,
    note: str = Form(""),
    user: User = Depends(require_login),
    service: BudgetService = Depends(get_budget_service),
    db: Session = Depends(get_db),
):
    _operation(db, operation_id, user)
    try:
        service.submit(operation_id, user.id, note.strip() or None)
    except DomainError as exc:
        flash(request, _message(exc), "error")
    else:
        flash(request, "Presupuesto enviado a revisión.", "success")
    return RedirectResponse(
        f"/operations/{operation_id}", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/operations/{operation_id}/budget/approve")
def approve_budget(
    request: Request,
    operation_id: int,
    note: str = Form(""),
    user: User = Depends(require_admin),
    service: BudgetService = Depends(get_budget_service),
    db: Session = Depends(get_db),
):
    _operation(db, operation_id, user)
    try:
        service.approve(operation_id, user.id, note.strip() or None)
    except DomainError as exc:
        flash(request, _message(exc), "error")
    else:
        flash(request, "Presupuesto aprobado.", "success")
    return RedirectResponse(
        f"/operations/{operation_id}", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/operations/{operation_id}/budget/reject")
def reject_budget(
    request: Request,
    operation_id: int,
    note: str = Form(""),
    user: User = Depends(require_admin),
    service: BudgetService = Depends(get_budget_service),
    db: Session = Depends(get_db),
):
    _operation(db, operation_id, user)
    try:
        service.reject(operation_id, user.id, note.strip() or None)
    except DomainError as exc:
        flash(request, _message(exc), "error")
    else:
        flash(request, "Presupuesto rechazado.", "success")
    return RedirectResponse(
        f"/operations/{operation_id}", status_code=status.HTTP_303_SEE_OTHER
    )
