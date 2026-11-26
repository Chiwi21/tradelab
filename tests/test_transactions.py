"""Pruebas de atomicidad en los flujos que escriben varias tablas.

Cada caso comprueba dos cosas: que un flujo exitoso confirma una sola vez, y
que un fallo en la auditoría revierte todo el bloque, sin dejar pagos,
operaciones ni estados a medias.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import date
from pathlib import Path

os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "admin123"

from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import (
    Alert,
    AuditLog,
    Document,
    DocumentType,
    Invoice,
    Operation,
    Payment,
    Shipment,
    User,
)
from app.repositories.alert_repository import SqlAlchemyAlertRepository
from app.repositories.audit_repository import SqlAlchemyAuditRepository
from app.repositories.billing_repository import SqlAlchemyBillingRepository
from app.repositories.document_repository import SqlAlchemyDocumentRepository
from app.repositories.logistics_repository import SqlAlchemyLogisticsRepository
from app.repositories.operation_repository import SqlAlchemyOperationRepository
from app.schemas import (
    DocumentCreate,
    InvoiceCreate,
    OperationCreate,
    PaymentCreate,
    ShipmentCreate,
)
from app.services.alert_service import AlertService
from app.services.audit_service import AuditService
from app.services.billing_service import BillingService
from app.services.document_service import DocumentService
from app.services.logistics_service import LogisticsService
from app.services.operation_service import OperationService
from seed import create_admin, seed_catalogs, seed_demo_operations, seed_users


class FailingAuditService:
    """Simula una auditoría que no puede escribir."""

    def log(self, *args, **kwargs):
        raise RuntimeError("auditoría no disponible")


class TransactionalityTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "tradelab_tx_test.db"
        self.engine = create_engine(
            f"sqlite:///{self.db_path}", connect_args={"check_same_thread": False}
        )

        @event.listens_for(self.engine, "connect")
        def _enable_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        Base.metadata.create_all(bind=self.engine)
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        self.db = self.Session()
        create_admin(self.db)
        catalog = seed_catalogs(self.db)
        users = seed_users(self.db, catalog)
        seed_demo_operations(self.db, catalog, users)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()
        self.temp_dir.cleanup()

    def _operation_id(self) -> int:
        return self.db.scalar(
            select(Operation.id)
            .where(Operation.items.any())
            .order_by(Operation.id)
        )

    def _count(self, model) -> int:
        return self.db.scalar(select(func.count()).select_from(model))

    def _count_commits(self, action):
        original = self.db.commit
        calls = {"count": 0}

        def counting_commit():
            calls["count"] += 1
            return original()

        self.db.commit = counting_commit
        try:
            result = action()
        finally:
            self.db.commit = original
        return result, calls["count"]

    def test_payment_and_invoice_status_commit_once(self):
        operation_id = self._operation_id()
        billing = BillingService(
            SqlAlchemyBillingRepository(self.db),
            SqlAlchemyOperationRepository(self.db),
            AuditService(SqlAlchemyAuditRepository(self.db)),
        )
        invoice = billing.create(InvoiceCreate(operation_id=operation_id), actor_id=1)
        invoice_id = invoice.id
        total = invoice.total
        self.assertGreater(total, 0)
        audit_before = self.db.scalar(
            select(func.count()).select_from(AuditLog).where(
                AuditLog.entity == "payments"
            )
        )

        _, commits = self._count_commits(
            lambda: billing.add_payment(
                PaymentCreate(invoice_id=invoice_id, amount=total), actor_id=1
            )
        )

        self.assertEqual(commits, 1)
        self.assertEqual(
            self.db.scalar(
                select(func.count()).select_from(Payment).where(
                    Payment.invoice_id == invoice_id
                )
            ),
            1,
        )
        refreshed = self.db.get(Invoice, invoice_id)
        self.assertEqual(refreshed.status, "PAID")
        self.assertEqual(
            self.db.scalar(
                select(func.count()).select_from(AuditLog).where(
                    AuditLog.entity == "payments"
                )
            ),
            audit_before + 1,
        )

    def test_payment_rolls_back_when_audit_fails(self):
        operation_id = self._operation_id()
        repository = SqlAlchemyBillingRepository(self.db)
        billing = BillingService(
            repository,
            SqlAlchemyOperationRepository(self.db),
            AuditService(SqlAlchemyAuditRepository(self.db)),
        )
        invoice = billing.create(InvoiceCreate(operation_id=operation_id), actor_id=1)
        invoice_id = invoice.id

        failing = BillingService(
            repository,
            SqlAlchemyOperationRepository(self.db),
            FailingAuditService(),
        )
        with self.assertRaises(RuntimeError):
            failing.add_payment(
                PaymentCreate(invoice_id=invoice_id, amount=invoice.total), actor_id=1
            )

        self.assertEqual(
            self.db.scalar(
                select(func.count()).select_from(Payment).where(
                    Payment.invoice_id == invoice_id
                )
            ),
            0,
        )
        self.assertEqual(self.db.get(Invoice, invoice_id).status, "ISSUED")

    def test_operation_rolls_back_when_audit_fails(self):
        before = self._count(Operation)
        service = OperationService(
            SqlAlchemyOperationRepository(self.db),
            SqlAlchemyOperationRepository(self.db),
            FailingAuditService(),
        )
        with self.assertRaises(RuntimeError):
            service.create(
                OperationCreate(type="IMPORT", user_id=self.db.scalar(
                    select(User.id).where(User.role == "IMPORTER")
                )),
                actor_id=1,
            )
        self.assertEqual(self._count(Operation), before)

    def test_operation_and_audit_commit_once(self):
        service = OperationService(
            SqlAlchemyOperationRepository(self.db),
            SqlAlchemyOperationRepository(self.db),
            AuditService(SqlAlchemyAuditRepository(self.db)),
        )
        before = self._count(Operation)
        operation, commits = self._count_commits(
            lambda: service.create(
                OperationCreate(type="IMPORT", user_id=self.db.scalar(
                    select(User.id).where(User.role == "IMPORTER")
                )),
                actor_id=1,
            )
        )
        self.assertEqual(commits, 1)
        self.assertEqual(self._count(Operation), before + 1)
        self.assertTrue(operation.code.startswith("OP-"))

    def test_alert_generation_commits_once(self):
        service = AlertService(
            SqlAlchemyAlertRepository(self.db),
            SqlAlchemyOperationRepository(self.db),
            SqlAlchemyDocumentRepository(self.db),
            SqlAlchemyBillingRepository(self.db),
            SqlAlchemyLogisticsRepository(self.db),
        )
        generated, commits = self._count_commits(service.generate_all)
        self.assertGreater(generated, 0)
        self.assertEqual(commits, 1)
        self.assertGreater(
            self.db.scalar(select(func.count()).select_from(Alert)), 0
        )

    def _document_service(self, audit=None) -> DocumentService:
        return DocumentService(
            SqlAlchemyDocumentRepository(self.db),
            SqlAlchemyOperationRepository(self.db),
            audit or AuditService(SqlAlchemyAuditRepository(self.db)),
        )

    def _logistics_service(self, audit=None) -> LogisticsService:
        return LogisticsService(
            SqlAlchemyLogisticsRepository(self.db),
            SqlAlchemyOperationRepository(self.db),
            audit or AuditService(SqlAlchemyAuditRepository(self.db)),
        )

    def _document_payload(self) -> DocumentCreate:
        document_type = self.db.scalar(
            select(DocumentType).where(DocumentType.code == "FACTURA_COM")
        )
        return DocumentCreate(
            operation_id=self._operation_id(),
            document_type_id=document_type.id,
            name="Factura de prueba",
            status="PENDING",
            issue_date=date.today(),
        )

    def _operation_without_shipment(self) -> int:
        return self.db.scalar(
            select(Operation.id)
            .outerjoin(Shipment, Shipment.operation_id == Operation.id)
            .where(Shipment.id.is_(None))
            .order_by(Operation.id)
        )

    def test_document_and_audit_commit_once(self):
        before = self._count(Document)
        document, commits = self._count_commits(
            lambda: self._document_service().create(self._document_payload(), actor_id=1)
        )
        self.assertEqual(commits, 1)
        self.assertEqual(self._count(Document), before + 1)
        self.assertIsNotNone(document.id)

    def test_document_rolls_back_when_audit_fails(self):
        before = self._count(Document)
        with self.assertRaises(RuntimeError):
            self._document_service(FailingAuditService()).create(
                self._document_payload(), actor_id=1
            )
        self.assertEqual(self._count(Document), before)

    def test_shipment_and_audit_commit_once(self):
        operation_id = self._operation_without_shipment()
        self.assertIsNotNone(operation_id)
        before = self._count(Shipment)
        shipment, commits = self._count_commits(
            lambda: self._logistics_service().create(
                ShipmentCreate(operation_id=operation_id), actor_id=1
            )
        )
        self.assertEqual(commits, 1)
        self.assertEqual(self._count(Shipment), before + 1)
        self.assertIsNotNone(shipment.id)

    def test_shipment_rolls_back_when_audit_fails(self):
        operation_id = self._operation_without_shipment()
        self.assertIsNotNone(operation_id)
        before = self._count(Shipment)
        with self.assertRaises(RuntimeError):
            self._logistics_service(FailingAuditService()).create(
                ShipmentCreate(operation_id=operation_id), actor_id=1
            )
        self.assertEqual(self._count(Shipment), before)


if __name__ == "__main__":
    unittest.main()
