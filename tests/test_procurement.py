from __future__ import annotations

import unittest
from decimal import Decimal
from types import SimpleNamespace

from app.constants import (
    BUDGET_APPROVED,
    BUDGET_DRAFT,
    PO_CANCELLED,
    PO_DRAFT,
    PO_PARTIAL,
    PO_RECEIVED,
    PO_SENT,
)
from app.services.errors import ValidationError
from app.services.procurement_service import ProcurementService


class FakeProcurementRepository:
    def __init__(self, operation, order=None):
        self.operation = operation
        self.order = order
        self.created = None
        self.commits = 0
        self.rollbacks = 0

    def get_operation(self, operation_id):
        return self.operation

    def get(self, order_id):
        return self.order

    def create_from_operation(
        self, operation_id, supplier_name, expected_date, notes, actor_id, commit=True
    ):
        self.created = (operation_id, supplier_name, expected_date, notes, actor_id)
        self.order = SimpleNamespace(
            id=1,
            number="PO-00001",
            status=PO_DRAFT,
            items=[
                SimpleNamespace(
                    id=1,
                    description="Producto",
                    quantity=Decimal("10"),
                    received_quantity=Decimal("0"),
                )
            ],
            receipts=[],
        )
        if commit:
            self.commits += 1
        return self.order

    def change_status(self, order_id, new_status, actor_id, commit=True):
        self.order.status = new_status
        return self.order

    def receive(self, order_id, quantities, actor_id, notes, commit=True):
        for item in self.order.items:
            item.received_quantity += quantities.get(item.id, Decimal("0"))
        if all(item.received_quantity >= item.quantity for item in self.order.items):
            self.order.status = PO_RECEIVED
        else:
            self.order.status = PO_PARTIAL
        return self.order

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class FakeAudit:
    def __init__(self, fail=False):
        self.fail = fail
        self.logs = []

    def log(self, user_id, action, entity, entity_id=None, detail=None, commit=True):
        if self.fail:
            raise RuntimeError("audit failure")
        self.logs.append(action)


def operation(budget=BUDGET_APPROVED, items=True):
    return SimpleNamespace(
        id=1,
        items=[SimpleNamespace()] if items else [],
        currency_id=1,
        trade_profile=SimpleNamespace(budget_status=budget),
    )


class ProcurementServiceTests(unittest.TestCase):
    def service(self, op=None, fail_audit=False):
        repo = FakeProcurementRepository(op or operation())
        audit = FakeAudit(fail=fail_audit)
        return ProcurementService(repo, audit), repo, audit

    def test_create_requires_approved_budget(self):
        service, repo, _ = self.service(operation(budget=BUDGET_DRAFT))
        with self.assertRaises(ValidationError):
            service.create_from_operation(1, "Proveedor", None, None, 2)
        self.assertIsNone(repo.created)

    def test_create_requires_items(self):
        service, repo, _ = self.service(operation(items=False))
        with self.assertRaises(ValidationError):
            service.create_from_operation(1, "Proveedor", None, None, 2)
        self.assertIsNone(repo.created)

    def test_create_requires_supplier(self):
        service, repo, _ = self.service()
        with self.assertRaises(ValidationError):
            service.create_from_operation(1, "  ", None, None, 2)
        self.assertIsNone(repo.created)

    def test_create_sends_lines_and_audit(self):
        service, repo, audit = self.service()
        order = service.create_from_operation(1, "Proveedor", None, "Nota", 2)
        self.assertEqual(order.number, "PO-00001")
        self.assertEqual(repo.commits, 1)
        self.assertEqual(audit.logs, ["PURCHASE_ORDER_CREATE"])

    def test_send_and_cancel(self):
        service, repo, _ = self.service()
        service.create_from_operation(1, "Proveedor", None, None, 2)
        service.send(1, 2)
        self.assertEqual(repo.order.status, PO_SENT)
        service.cancel(1, 2)
        self.assertEqual(repo.order.status, PO_CANCELLED)

    def test_cannot_send_twice(self):
        service, repo, _ = self.service()
        service.create_from_operation(1, "Proveedor", None, None, 2)
        service.send(1, 2)
        with self.assertRaises(ValidationError):
            service.send(1, 2)

    def test_partial_and_full_receipt(self):
        service, repo, _ = self.service()
        service.create_from_operation(1, "Proveedor", None, None, 2)
        service.send(1, 2)
        service.receive(1, {1: Decimal("4")}, 2)
        self.assertEqual(repo.order.status, PO_PARTIAL)
        self.assertEqual(repo.order.items[0].received_quantity, Decimal("4"))
        service.receive(1, {1: Decimal("6")}, 2)
        self.assertEqual(repo.order.status, PO_RECEIVED)
        self.assertEqual(repo.order.items[0].received_quantity, Decimal("10"))

    def test_receive_cannot_exceed_pending(self):
        service, repo, _ = self.service()
        service.create_from_operation(1, "Proveedor", None, None, 2)
        service.send(1, 2)
        with self.assertRaises(ValidationError):
            service.receive(1, {1: Decimal("11")}, 2)
        self.assertEqual(repo.order.status, PO_SENT)

    def test_receive_requires_quantity(self):
        service, repo, _ = self.service()
        service.create_from_operation(1, "Proveedor", None, None, 2)
        service.send(1, 2)
        with self.assertRaises(ValidationError):
            service.receive(1, {}, 2)

    def test_cancel_with_receipts_fails(self):
        service, repo, _ = self.service()
        service.create_from_operation(1, "Proveedor", None, None, 2)
        service.send(1, 2)
        repo.order.receipts = [object()]
        with self.assertRaises(ValidationError):
            service.cancel(1, 2)

    def test_audit_failure_rolls_back(self):
        service, repo, _ = self.service(fail_audit=True)
        with self.assertRaises(RuntimeError):
            service.create_from_operation(1, "Proveedor", None, None, 2)
        self.assertEqual(repo.rollbacks, 1)


if __name__ == "__main__":
    unittest.main()
