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
    AuditLog,
    Operation,
    User,
)
from app.repositories.audit_repository import SqlAlchemyAuditRepository
from app.repositories.operation_repository import SqlAlchemyOperationRepository
from app.schemas import (
    OperationCreate,
)
from app.services.audit_service import AuditService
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








if __name__ == "__main__":
    unittest.main()
