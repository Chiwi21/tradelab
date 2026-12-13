from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.constants import PO_DRAFT, PO_SENT
from app.core.costing import money
from app.models import (
    Operation,
    OperationItem,
    PurchaseOrder,
    PurchaseOrderItem,
)


class SqlAlchemyPurchaseOrderRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_operation(self, operation_id: int) -> Operation | None:
        return self.db.scalars(
            select(Operation)
            .options(
                joinedload(Operation.trade_profile),
                selectinload(Operation.items).joinedload(OperationItem.product),
            )
            .where(Operation.id == operation_id)
        ).first()

    def get(self, order_id: int) -> PurchaseOrder | None:
        return self.db.scalars(
            select(PurchaseOrder)
            .options(
                joinedload(PurchaseOrder.operation),
                selectinload(PurchaseOrder.items).joinedload(
                    PurchaseOrderItem.product
                ),
            )
            .where(PurchaseOrder.id == order_id)
        ).first()

    def list_for_operation(self, operation_id: int):
        return self.db.scalars(
            select(PurchaseOrder)
            .options(selectinload(PurchaseOrder.items))
            .where(PurchaseOrder.operation_id == operation_id)
            .order_by(PurchaseOrder.id.desc())
        ).all()

    def create_from_operation(
        self,
        operation_id: int,
        supplier_name: str,
        expected_date,
        notes: str | None,
        actor_id: int | None,
        commit: bool = True,
    ) -> PurchaseOrder:
        operation = self.get_operation(operation_id)
        if operation is None:
            raise ValueError("Operación no encontrada.")

        order = PurchaseOrder(
            number="",
            operation_id=operation.id,
            supplier_name=supplier_name,
            currency_id=operation.currency_id,
            status=PO_DRAFT,
            expected_date=expected_date,
            notes=notes,
            created_by_id=actor_id,
        )
        self.db.add(order)
        self.db.flush()

        order.number = f"PO-{order.id:05d}"
        subtotal = Decimal("0")
        for item in operation.items:
            line_total = money(item.quantity * item.unit_price)
            subtotal += line_total
            self.db.add(
                PurchaseOrderItem(
                    order_id=order.id,
                    product_id=item.product_id,
                    description=item.description or item.product.name,
                    quantity=item.quantity,
                    unit_price=item.unit_price,
                    subtotal=line_total,
                    received_quantity=Decimal("0"),
                )
            )
        order.subtotal = money(subtotal)
        order.total = money(subtotal)

        if commit:
            self.db.commit()
            self.db.refresh(order)
        else:
            self.db.flush()
        return order

    def change_status(
        self,
        order_id: int,
        new_status: str,
        actor_id: int | None,
        commit: bool = True,
    ) -> PurchaseOrder:
        order = self.get(order_id)
        if order is None:
            raise ValueError("Orden de compra no encontrada.")
        order.status = new_status
        if new_status == PO_SENT:
            order.sent_at = datetime.now()
        if commit:
            self.db.commit()
            self.db.refresh(order)
        else:
            self.db.flush()
        return order

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()
