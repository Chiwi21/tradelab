from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.constants import (
    PO_DRAFT,
    PO_PARTIAL,
    PO_RECEIVED,
    PO_SENT,
)
from app.core.costing import money
from app.models import (
    GoodsReceipt,
    GoodsReceiptItem,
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
                selectinload(PurchaseOrder.receipts).selectinload(GoodsReceipt.items),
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

    def receive(
        self,
        order_id: int,
        quantities: dict[int, Decimal],
        actor_id: int | None,
        notes: str | None,
        commit: bool = True,
    ) -> PurchaseOrder:
        order = self.get(order_id)
        if order is None:
            raise ValueError("Orden de compra no encontrada.")
        if not quantities:
            raise ValueError("Registra al menos una cantidad recibida.")

        receipt = GoodsReceipt(
            order_id=order.id,
            received_by_id=actor_id,
            notes=notes,
        )
        self.db.add(receipt)
        self.db.flush()

        for item in order.items:
            quantity = quantities.get(item.id, Decimal("0"))
            if quantity <= 0:
                continue
            self.db.add(
                GoodsReceiptItem(
                    receipt_id=receipt.id,
                    order_item_id=item.id,
                    quantity=quantity,
                )
            )
            item.received_quantity = (item.received_quantity or Decimal("0")) + quantity

        received_all = all(
            (item.received_quantity or Decimal("0")) >= item.quantity
            for item in order.items
        )
        order.status = PO_RECEIVED if received_all else PO_PARTIAL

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
