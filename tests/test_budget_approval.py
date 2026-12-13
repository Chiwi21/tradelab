from __future__ import annotations

import unittest
from decimal import Decimal
from types import SimpleNamespace

from app.constants import (
    BUDGET_APPROVED,
    BUDGET_DRAFT,
    BUDGET_REJECTED,
    BUDGET_SUBMITTED,
    PO_RECEIVED,
    PO_SENT,
    STATUS_DONE,
    STATUS_IN_PROGRESS,
)
from app.services.budget_service import BudgetService
from app.services.errors import ValidationError
from app.services.operation_service import OperationService


class FakeBudgetRepository:
    def __init__(self, profile, status=BUDGET_DRAFT):
        self.profile = profile
        self.status = status
        self.entries = []
        self.commits = 0
        self.rollbacks = 0
        self._before = status

    def get_profile_by_operation(self, operation_id):
        return self.profile

    def current_status(self, profile_id):
        return self.status

    def history(self, profile_id):
        return list(self.entries)

    def add(self, profile_id, from_status, to_status, actor_id, note, commit=True):
        self._before = self.status
        self.status = to_status
        entry = SimpleNamespace(
            profile_id=profile_id,
            from_status=from_status,
            to_status=to_status,
            actor_id=actor_id,
            note=note,
        )
        self.entries.append(entry)
        if commit:
            self.commits += 1
        return entry

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1
        self.status = self._before


class FakeAudit:
    def __init__(self, fail=False):
        self.fail = fail
        self.logs = []

    def log(self, user_id, action, entity, entity_id=None, detail=None, commit=True):
        if self.fail:
            raise RuntimeError("audit failure")
        self.logs.append((action, entity, entity_id, detail))


def profile(budget="1000", items=True):
    return SimpleNamespace(
        id=1,
        budget=Decimal(budget),
        operation=SimpleNamespace(items=[object()] if items else []),
    )


class BudgetServiceTests(unittest.TestCase):
    def service(self, repo_profile=None, status=BUDGET_DRAFT, fail_audit=False):
        repo = FakeBudgetRepository(repo_profile or profile(), status=status)
        audit = FakeAudit(fail=fail_audit)
        return BudgetService(repo, audit), repo, audit

    def test_submit_requires_budget(self):
        service, repo, _ = self.service(profile(budget="0"))
        with self.assertRaises(ValidationError):
            service.submit(10, actor_id=2)
        self.assertEqual(repo.status, BUDGET_DRAFT)
        self.assertEqual(repo.commits, 0)

    def test_submit_requires_products(self):
        service, repo, _ = self.service(profile(items=False))
        with self.assertRaises(ValidationError):
            service.submit(10, actor_id=2)
        self.assertEqual(repo.status, BUDGET_DRAFT)

    def test_submit_then_approve(self):
        service, repo, audit = self.service()
        service.submit(10, actor_id=2, note="Listo")
        self.assertEqual(repo.status, BUDGET_SUBMITTED)
        service.approve(10, actor_id=1, note="OK")
        self.assertEqual(repo.status, BUDGET_APPROVED)
        self.assertEqual(len(repo.entries), 2)
        self.assertEqual(repo.commits, 2)
        self.assertEqual([log[0] for log in audit.logs], ["BUDGET_SUBMIT", "BUDGET_APPROVE"])

    def test_reject_requires_reason(self):
        service, repo, _ = self.service(status=BUDGET_SUBMITTED)
        with self.assertRaises(ValidationError):
            service.reject(10, actor_id=1, note="")
        self.assertEqual(repo.status, BUDGET_SUBMITTED)

    def test_reject_then_resubmit(self):
        service, repo, _ = self.service(status=BUDGET_SUBMITTED)
        service.reject(10, actor_id=1, note="Falta detalle")
        self.assertEqual(repo.status, BUDGET_REJECTED)
        service.submit(10, actor_id=2)
        self.assertEqual(repo.status, BUDGET_SUBMITTED)

    def test_approve_twice_fails(self):
        service, repo, _ = self.service()
        service.submit(10, actor_id=2)
        service.approve(10, actor_id=1)
        with self.assertRaises(ValidationError):
            service.approve(10, actor_id=1)
        self.assertEqual(repo.status, BUDGET_APPROVED)

    def test_audit_failure_rolls_back(self):
        service, repo, _ = self.service(fail_audit=True)
        with self.assertRaises(RuntimeError):
            service.submit(10, actor_id=2)
        self.assertEqual(repo.rollbacks, 1)
        self.assertEqual(repo.status, BUDGET_DRAFT)


class FakeReader:
    def __init__(self, operation):
        self.operation = operation

    def get(self, operation_id):
        return self.operation


class FakeWriter:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0

    def change_status(self, operation_id, new_status, actor_id, note, commit=True):
        return SimpleNamespace(id=operation_id, status=new_status)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


class OperationClosureTests(unittest.TestCase):
    def test_done_requires_approved_budget(self):
        operation = SimpleNamespace(
            id=1,
            status=STATUS_IN_PROGRESS,
            trade_profile=SimpleNamespace(budget_status=BUDGET_DRAFT),
            purchase_orders=[],
        )
        writer = FakeWriter()
        service = OperationService(FakeReader(operation), writer, FakeAudit())
        with self.assertRaises(ValidationError):
            service.change_status(1, STATUS_DONE, actor_id=1)
        self.assertEqual(writer.commits, 0)

        operation.trade_profile.budget_status = BUDGET_APPROVED
        operation.purchase_orders = [SimpleNamespace(status=PO_SENT)]
        with self.assertRaises(ValidationError):
            service.change_status(1, STATUS_DONE, actor_id=1)

        operation.purchase_orders = [SimpleNamespace(status=PO_RECEIVED)]
        service.change_status(1, STATUS_DONE, actor_id=1)
        self.assertEqual(writer.commits, 1)


if __name__ == "__main__":
    unittest.main()
