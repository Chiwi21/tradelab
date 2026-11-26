"""Permisos de autoservicio del dueño de una operación.

El dueño puede gestionar los datos de su propia operación: ítems, documentos,
embarque y estado. No puede tocar operaciones ajenas ni módulos financieros.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "admin123"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import DocumentType, Operation, Product, User
from seed import (
    create_admin,
    generate_alerts,
    seed_catalogs,
    seed_demo_operations,
    seed_users,
)


class OwnerPermissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.temp_dir.name) / "tradelab_owner_test.db"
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

    def _login(self, username: str, password: str = "demo123") -> None:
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
            self.assertIsNotNone(operation)
            return operation.id
        finally:
            db.close()

    def _first(self, model):
        db = self.Session()
        try:
            return db.scalar(select(model).order_by(model.id))
        finally:
            db.close()

    def _set_status(self, operation_id: int, status: str) -> None:
        db = self.Session()
        try:
            db.get(Operation, operation_id).status = status
            db.commit()
        finally:
            db.close()

    def test_owner_can_edit_own_operation(self):
        self._login("carlos.import")
        operation_id = self._operation_id("carlos.import")
        response = self.client.get(f"/operations/{operation_id}/edit")
        self.assertEqual(response.status_code, 200, response.text)

    def test_owner_edit_form_keeps_operation_status(self):
        self._login("carlos.import")
        operation_id = self._operation_id("carlos.import")
        self._set_status(operation_id, "IN_PROGRESS")
        response = self.client.get(f"/operations/{operation_id}/edit")
        self.assertEqual(response.status_code, 200, response.text)
        # El formulario no debe degradar el estado a PENDING al editar.
        self.assertIn('name="status" value="IN_PROGRESS"', response.text)
        self.assertIn('name="type" value="IMPORT"', response.text)

    def test_owner_can_add_item_to_own_operation(self):
        self._login("carlos.import")
        operation_id = self._operation_id("carlos.import")
        product = self._first(Product)
        response = self.client.post(
            f"/operations/{operation_id}/items",
            data={
                "product_id": product.id,
                "quantity": "2",
                "unit_price": "10",
                "description": "Ítem de prueba",
            },
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertTrue(response.headers["location"].startswith(f"/operations/{operation_id}"))

    def test_owner_can_change_status_of_own_operation(self):
        self._login("carlos.import")
        operation_id = self._operation_id("carlos.import")
        self._set_status(operation_id, "PENDING")
        response = self.client.post(
            f"/operations/{operation_id}/status",
            data={"status": "IN_PROGRESS", "note": "Avance del dueño"},
        )
        self.assertEqual(response.status_code, 303, response.text)
        db = self.Session()
        try:
            self.assertEqual(db.get(Operation, operation_id).status, "IN_PROGRESS")
        finally:
            db.close()

    def test_owner_can_create_document_for_own_operation(self):
        self._login("carlos.import")
        operation_id = self._operation_id("carlos.import")
        document_type = self._first(DocumentType)
        response = self.client.post(
            "/documents/new",
            data={
                "operation_id": operation_id,
                "document_type_id": document_type.id,
                "name": "Documento del dueño",
                "status": "PENDING",
                "issue_date": date.today().isoformat(),
                "expiry_date": (date.today() + timedelta(days=90)).isoformat(),
            },
        )
        self.assertEqual(response.status_code, 303, response.text)

    def test_owner_can_create_shipment_for_own_operation(self):
        self._login("alfredo1")
        operation_id = self._operation_id("alfredo1")
        response = self.client.post(
            "/shipments/new",
            data={"operation_id": operation_id, "status": "PENDING"},
        )
        self.assertEqual(response.status_code, 303, response.text)

    def test_non_owner_cannot_add_item(self):
        self._login("maria.export")
        operation_id = self._operation_id("carlos.import")
        product = self._first(Product)
        response = self.client.post(
            f"/operations/{operation_id}/items",
            data={"product_id": product.id, "quantity": "1", "unit_price": "1"},
        )
        self.assertEqual(response.status_code, 403, response.text)

    def test_non_owner_cannot_create_document(self):
        self._login("maria.export")
        operation_id = self._operation_id("carlos.import")
        document_type = self._first(DocumentType)
        response = self.client.post(
            "/documents/new",
            data={
                "operation_id": operation_id,
                "document_type_id": document_type.id,
                "name": "Intento ajeno",
                "status": "PENDING",
            },
        )
        self.assertEqual(response.status_code, 403, response.text)

    def test_non_owner_cannot_create_shipment(self):
        self._login("maria.export")
        operation_id = self._operation_id("carlos.import")
        response = self.client.post(
            "/shipments/new",
            data={"operation_id": operation_id, "status": "PENDING"},
        )
        self.assertEqual(response.status_code, 403, response.text)

    def test_owner_cannot_access_billing(self):
        self._login("carlos.import")
        self.assertEqual(self.client.get("/invoices").status_code, 403)
        self.assertEqual(self.client.get("/invoices/new").status_code, 403)


if __name__ == "__main__":
    unittest.main()
