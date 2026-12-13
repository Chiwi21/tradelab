from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.access import ensure_operation_access
from app.constants import PURCHASE_ORDER_STATUSES
from app.database import get_db
from app.dependencies import get_procurement_service
from app.flash import flash
from app.models import Operation, PurchaseOrder, User
from app.security import require_login
from app.services.errors import DomainError, ValidationError
from app.services.procurement_service import ProcurementService
from app.templating import templates

router = APIRouter(tags=["compras"])


def _operation(db: Session, operation_id: int, user: User) -> Operation:
    operation = db.get(Operation, operation_id)
    if operation is None:
        raise HTTPException(status_code=404, detail="Operación no encontrada.")
    ensure_operation_access(operation, user)
    return operation


def _order(db: Session, order_id: int, user: User) -> PurchaseOrder:
    order = db.get(PurchaseOrder, order_id)
    if order is None:
        raise HTTPException(status_code=404, detail="Orden no encontrada.")
    ensure_operation_access(order.operation, user)
    return order


def _message(exc: DomainError) -> str:
    if isinstance(exc, ValidationError) and exc.errors:
        return exc.errors[0]
    return str(exc)


@router.post("/operations/{operation_id}/purchase-orders")
def create_purchase_order(
    request: Request,
    operation_id: int,
    supplier_name: str = Form(...),
    expected_date: str = Form(""),
    notes: str = Form(""),
    user: User = Depends(require_login),
    service: ProcurementService = Depends(get_procurement_service),
    db: Session = Depends(get_db),
):
    _operation(db, operation_id, user)
    try:
        expected = date.fromisoformat(expected_date) if expected_date else None
        order = service.create_from_operation(
            operation_id,
            supplier_name,
            expected,
            notes.strip() or None,
            user.id,
        )
    except ValueError:
        flash(request, "La fecha esperada no es válida.", "error")
        return RedirectResponse(
            f"/operations/{operation_id}", status_code=status.HTTP_303_SEE_OTHER
        )
    except DomainError as exc:
        flash(request, _message(exc), "error")
        return RedirectResponse(
            f"/operations/{operation_id}", status_code=status.HTTP_303_SEE_OTHER
        )
    flash(request, f"Orden {order.number} creada.", "success")
    return RedirectResponse(
        f"/purchase-orders/{order.id}", status_code=status.HTTP_303_SEE_OTHER
    )


@router.get("/purchase-orders/{order_id}")
def purchase_order_detail(
    request: Request,
    order_id: int,
    user: User = Depends(require_login),
    service: ProcurementService = Depends(get_procurement_service),
    db: Session = Depends(get_db),
):
    order = _order(db, order_id, user)
    return templates.TemplateResponse(
        request,
        "procurement/order_detail.html",
        {
            "user": user,
            "order": order,
            "can_manage": user.role == "ADMIN" or order.operation.user_id == user.id,
            "is_admin": user.role == "ADMIN",
            "status_labels": PURCHASE_ORDER_STATUSES,
        },
    )


@router.post("/purchase-orders/{order_id}/send")
def send_purchase_order(
    request: Request,
    order_id: int,
    user: User = Depends(require_login),
    service: ProcurementService = Depends(get_procurement_service),
    db: Session = Depends(get_db),
):
    _order(db, order_id, user)
    try:
        service.send(order_id, user.id)
    except DomainError as exc:
        flash(request, _message(exc), "error")
    else:
        flash(request, "Orden enviada.", "success")
    return RedirectResponse(
        f"/purchase-orders/{order_id}", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/purchase-orders/{order_id}/receive")
async def receive_purchase_order(
    request: Request,
    order_id: int,
    user: User = Depends(require_login),
    service: ProcurementService = Depends(get_procurement_service),
    db: Session = Depends(get_db),
):
    _order(db, order_id, user)
    form = await request.form()
    try:
        quantities = {}
        for key, value in form.items():
            if not key.startswith("qty_"):
                continue
            item_id = int(key.removeprefix("qty_"))
            amount = Decimal(str(value or "0"))
            if amount > 0:
                quantities[item_id] = amount
        service.receive(
            order_id,
            quantities,
            user.id,
            str(form.get("notes") or "").strip() or None,
        )
    except (InvalidOperation, ValueError):
        flash(request, "La cantidad recibida no es válida.", "error")
    except DomainError as exc:
        flash(request, _message(exc), "error")
    else:
        flash(request, "Recepción registrada.", "success")
    return RedirectResponse(
        f"/purchase-orders/{order_id}", status_code=status.HTTP_303_SEE_OTHER
    )


@router.post("/purchase-orders/{order_id}/cancel")
def cancel_purchase_order(
    request: Request,
    order_id: int,
    user: User = Depends(require_login),
    service: ProcurementService = Depends(get_procurement_service),
    db: Session = Depends(get_db),
):
    _order(db, order_id, user)
    try:
        service.cancel(order_id, user.id)
    except DomainError as exc:
        flash(request, _message(exc), "error")
    else:
        flash(request, "Orden cancelada.", "success")
    return RedirectResponse(
        f"/purchase-orders/{order_id}", status_code=status.HTTP_303_SEE_OTHER
    )
