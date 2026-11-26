"""Pruebas del expediente digital de la operación."""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace

os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "admin123"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import Operation, User
from app.services.operation_dossier import (
    build_next_action,
    build_summary,
    build_timeline,
)
from seed import (
    create_admin,
    generate_alerts,
    seed_catalogs,
    seed_demo_operations,
    seed_users,
)


class ExpedienteIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.temp_dir.name) / "tradelab_expediente_test.db"
        cls.engine = create_engine(
            f"sqlite:///{cls.db_path}", connect_args={"check_same_thread": False}
        )

        @event.listens_for(cls.engine, "connect")
        def _enable_foreign_keys(connection, _record):
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        Base.metadata.create_all(bind=cls.engine)
        cls.Session = sessionmaker(bind=cls.engine, autoflush=False, autocommit=False)

        db = cls.Session()
        try:
            create_admin(db)
            catalog_data = seed_catalogs(db)
            demo_users = seed_users(db, catalog_data)
            seed_demo_operations(db, catalog_data, demo_users)
            generate_alerts(db)
        finally:
            db.close()

        def override_get_db():
            session = cls.Session()
            try:
                yield session
            finally:
                session.close()

        app.dependency_overrides[get_db] = override_get_db
        cls.client = TestClient(app, follow_redirects=False, raise_server_exceptions=False)

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.pop(get_db, None)
        cls.client.close()
        cls.engine.dispose()
        cls.temp_dir.cleanup()

    def _login(self, username: str, password: str) -> None:
        self.client.post("/logout")
        response = self.client.post(
            "/login", data={"username": username, "password": password}
        )
        self.assertEqual(response.status_code, 303, response.text)

    def _operation_id(self, username: str) -> int:
        db = self.Session()
        try:
            operation = (
                db.query(Operation)
                .join(User)
                .filter(User.username == username)
                .order_by(Operation.id)
                .first()
            )
            self.assertIsNotNone(operation, f"No hay operaciones para {username}")
            return operation.id
        finally:
            db.close()

    def test_expediente_renders_for_admin(self):
        self._login("admin", "admin123")
        operation_id = self._operation_id("carlos.import")
        response = self.client.get(f"/operations/{operation_id}/expediente")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("Expediente digital", response.text)
        self.assertIn("PRÓXIMA ACCIÓN", response.text)
        self.assertIn("Línea de tiempo", response.text)
        self.assertIn("Estado del expediente", response.text)

    def test_expediente_blocks_non_owner(self):
        carlos_operation = self._operation_id("carlos.import")
        self._login("pepito", "demo123")
        response = self.client.get(f"/operations/{carlos_operation}/expediente")
        self.assertEqual(response.status_code, 403, response.text)

    def test_expediente_suggests_adding_products_for_empty_operation(self):
        self._login("admin", "admin123")
        db = self.Session()
        try:
            pepito = db.query(User).filter_by(username="pepito").one()
            operation = Operation(
                code="OP-TEST-EXPEDIENTE",
                type="IMPORT",
                status="PENDING",
                operation_date=date.today(),
                user_id=pepito.id,
            )
            db.add(operation)
            db.commit()
            operation_id = operation.id
        finally:
            db.close()

        response = self.client.get(f"/operations/{operation_id}/expediente")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("Agregar productos", response.text)


class NextActionRuleTests(unittest.TestCase):
    def _operation(self, **overrides):
        values = {
            "id": 1,
            "code": "OP-1",
            "type": "IMPORT",
            "status": "PENDING",
            "items": [object()],
            "shipment": None,
            "invoices": [],
            "alerts": [],
            "status_history": [],
            "documents": [],
            "cost_scenarios": [],
            "created_at": datetime.now(),
        }
        values.update(overrides)
        return SimpleNamespace(**values)

    def _checklist_entry(self, *, required=True, complete=False, document=None, name="Factura comercial"):
        return SimpleNamespace(
            document_type=SimpleNamespace(name=name, is_required=required),
            is_complete=complete,
            document=document,
        )

    def test_empty_operation_asks_for_products(self):
        operation = self._operation(items=[])
        summary = build_summary(operation, [])
        action = build_next_action(operation, [], summary)
        self.assertIn("Agregar productos", action["title"])

    def test_missing_document_asks_to_register_it(self):
        operation = self._operation()
        checklist = [self._checklist_entry()]
        summary = build_summary(operation, checklist)
        action = build_next_action(operation, checklist, summary)
        self.assertIn("Registrar Factura comercial", action["title"])
        self.assertIn(f"/documents/new?operation_id={operation.id}", action["url"])

    def test_complete_documents_ask_for_shipment(self):
        operation = self._operation()
        checklist = [self._checklist_entry(complete=True, document=object())]
        summary = build_summary(operation, checklist)
        action = build_next_action(operation, checklist, summary)
        self.assertIn("Registrar embarque", action["title"])

    def test_closed_operation_has_no_pending_action(self):
        operation = self._operation(status="DONE")
        summary = build_summary(operation, [])
        action = build_next_action(operation, [], summary)
        self.assertIn("cerrada", action["title"].lower())

    def test_timeline_starts_with_creation(self):
        operation = self._operation()
        timeline = build_timeline(operation)
        self.assertTrue(timeline)
        self.assertEqual(timeline[-1]["title"], "Operación creada")


if __name__ == "__main__":
    unittest.main()
