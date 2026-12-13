from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.constants import (
    BUDGET_APPROVED,
    PO_CANCELLED,
    PO_DRAFT,
    PO_PARTIAL,
    PO_RECEIVED,
    PO_SENT,
    PURCHASE_ORDER_FLOW,
)
from app.repositories.protocols import PurchaseOrderRepository
from app.services.audit_service import AuditService
from app.services.errors import NotFoundError, ValidationError


class ProcurementService:
    """Órdenes de compra creadas desde una operación aprobada."""

    def __init__(self, repository: PurchaseOrderRepository, audit: AuditService):
        self.repository = repository
        self.audit = audit

    def list_for_operation(self, operation_id: int):
        return self.repository.list_for_operation(operation_id)

    def get(self, order_id: int):
        order = self.repository.get(order_id)
        if order is None:
            raise NotFoundError("Orden de compra no encontrada.")
        return order

    def create_from_operation(
        self,
        operation_id: int,
        supplier_name: str,
        expected_date: date | None,
        notes: str | None,
        actor_id: int | None,
        commit: bool = True,
    ):
        operation = self.repository.get_operation(operation_id)
        if operation is None:
            raise NotFoundError("Operación no encontrada.")
        profile = operation.trade_profile
        if profile is None or profile.budget_status != BUDGET_APPROVED:
            raise ValidationError(
                ["El presupuesto debe estar aprobado antes de crear una orden."]
            )
        if not operation.items:
            raise ValidationError(
                ["Agrega al menos un producto antes de crear la orden."]
            )
        supplier = (supplier_name or "").strip()
        if not supplier:
            raise ValidationError(["Indica el proveedor de la orden."])

        try:
            order = self.repository.create_from_operation(
                operation_id,
                supplier,
                expected_date,
                notes,
                actor_id,
                commit=False,
            )
            self.audit.log(
                actor_id,
                "PURCHASE_ORDER_CREATE",
                "purchase_orders",
                order.id,
                f"{order.number}: {supplier}",
                commit=False,
            )
            if commit:
                self.repository.commit()
            return order
        except Exception:
            self.repository.rollback()
            raise

    def send(self, order_id: int, actor_id: int | None, commit: bool = True):
        order = self.get(order_id)
        if order.status != PO_DRAFT:
            raise ValidationError(["Solo se puede enviar una orden en borrador."])
        if not order.items:
            raise ValidationError(["La orden no tiene líneas."])
        return self._transition(
            order, PO_SENT, actor_id, "PURCHASE_ORDER_SEND", commit
        )

    def cancel(self, order_id: int, actor_id: int | None, commit: bool = True):
        order = self.get(order_id)
        if order.status not in (PO_DRAFT, PO_SENT):
            raise ValidationError(["Esta orden ya no se puede cancelar."])
        if order.receipts:
            raise ValidationError(
                ["No se puede cancelar una orden con recepciones registradas."]
            )
        return self._transition(
            order, PO_CANCELLED, actor_id, "PURCHASE_ORDER_CANCEL", commit
        )

    def receive(
        self,
        order_id: int,
        quantities: dict[int, Decimal],
        actor_id: int | None,
        notes: str | None = None,
        commit: bool = True,
    ):
        order = self.get(order_id)
        if order.status not in (PO_SENT, PO_PARTIAL):
            raise ValidationError(
                ["Solo se puede recibir una orden enviada o parcial."]
            )
        clean: dict[int, Decimal] = {}
        for item in order.items:
            quantity = quantities.get(item.id, Decimal("0"))
            if quantity < 0:
                raise ValidationError(["La cantidad recibida no puede ser negativa."])
            pending = item.quantity - (item.received_quantity or Decimal("0"))
            if quantity > pending:
                raise ValidationError(
                    [f"La cantidad recibida supera lo pendiente en {item.description or item.id}."]
                )
            if quantity > 0:
                clean[item.id] = quantity
        if not clean:
            raise ValidationError(["Registra al menos una cantidad recibida."])

        try:
            updated = self.repository.receive(
                order_id, clean, actor_id, notes, commit=False
            )
            self.audit.log(
                actor_id,
                "PURCHASE_ORDER_RECEIVE",
                "purchase_orders",
                order.id,
                f"{order.number}: recepción registrada",
                commit=False,
            )
            if commit:
                self.repository.commit()
            return updated
        except Exception:
            self.repository.rollback()
            raise

    def _transition(self, order, new_status, actor_id, action, commit):
        if new_status not in PURCHASE_ORDER_FLOW.get(order.status, ()):
            raise ValidationError(["Transición de orden no permitida."])
        try:
            updated = self.repository.change_status(
                order.id, new_status, actor_id, commit=False
            )
            self.audit.log(
                actor_id,
                action,
                "purchase_orders",
                order.id,
                f"{order.number}: {order.status} -> {new_status}",
                commit=False,
            )
            if commit:
                self.repository.commit()
            return updated
        except Exception:
            self.repository.rollback()
            raise
