"""Pruebas de conexión automática entre módulos.

Cubre dos huecos del sistema: las alertas que antes había que generar a mano y
las solicitudes de soporte que nunca se cerraban.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from datetime import date
from pathlib import Path

os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "admin123"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, func, select
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import Alert, DocumentType, Operation, SupportTicket, User
from seed import (
    create_admin,
    generate_alerts,
    seed_catalogs,
    seed_demo_operations,
    seed_users,
)


class ModuleIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.temp_dir.name) / "tradelab_hooks_test.db"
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

    def test_creating_operation_generates_its_alerts_automatically(self):
        self._login("carlos.import")
        response = self.client.post(
            "/operations/new", data={"type": "IMPORT", "status": "PENDING"}
        )
        self.assertEqual(response.status_code, 303, response.text)
        operation_id = int(response.headers["location"].rstrip("/").split("/")[-1])

        db = self.Session()
        try:
            alerts = (
                db.query(Alert).filter(Alert.operation_id == operation_id).all()
            )
            self.assertGreater(len(alerts), 0)
        finally:
            db.close()

    def test_status_change_refreshes_alerts_of_that_operation(self):
        self._login("alfredo1")
        db = self.Session()
        try:
            operation = (
                db.query(Operation)
                .join(User)
                .filter(User.username == "alfredo1")
                .order_by(Operation.id)
                .first()
            )
            operation_id = operation.id
            operation.status = "PENDING"
            db.query(Alert).filter(Alert.operation_id == operation_id).delete()
            db.commit()
            self.assertEqual(
                db.scalar(
                    select(func.count())
                    .select_from(Alert)
                    .where(Alert.operation_id == operation_id)
                ),
                0,
            )
        finally:
            db.close()

        response = self.client.post(
            f"/operations/{operation_id}/status",
            data={"status": "IN_PROGRESS", "note": "Cambio de prueba"},
        )
        self.assertEqual(response.status_code, 303, response.text)

        db = self.Session()
        try:
            self.assertGreater(
                db.scalar(
                    select(func.count())
                    .select_from(Alert)
                    .where(Alert.operation_id == operation_id)
                ),
                0,
            )
        finally:
            db.close()

    def test_adding_a_required_document_resolves_its_alert(self):
        self._login("carlos.import")
        created = self.client.post(
            "/operations/new", data={"type": "IMPORT", "status": "PENDING"}
        )
        self.assertEqual(created.status_code, 303, created.text)
        operation_id = int(created.headers["location"].rstrip("/").split("/")[-1])

        db = self.Session()
        try:
            document_type = (
                db.query(DocumentType).filter(DocumentType.code == "FACTURA_COM").one()
            )
            document_type_id = document_type.id
            fingerprint = f"missing:{operation_id}:{document_type_id}"
            alert = db.query(Alert).filter(Alert.fingerprint == fingerprint).one()
            self.assertEqual(alert.status, "OPEN")
        finally:
            db.close()

        response = self.client.post(
            "/documents/new",
            data={
                "operation_id": operation_id,
                "document_type_id": document_type_id,
                "name": "Factura comercial de prueba",
                "status": "APPROVED",
                "issue_date": date.today().isoformat(),
            },
        )
        self.assertEqual(response.status_code, 303, response.text)

        db = self.Session()
        try:
            alert = db.query(Alert).filter(Alert.fingerprint == fingerprint).one()
            self.assertEqual(alert.status, "RESOLVED")
        finally:
            db.close()

    def test_admin_can_close_and_reopen_a_ticket(self):
        self._login("carlos.import")
        created = self.client.post(
            "/ayuda",
            data={
                "subject": "Consulta de prueba",
                "message": "Mensaje suficientemente largo para pasar la validación.",
            },
        )
        self.assertEqual(created.status_code, 303, created.text)

        db = self.Session()
        try:
            ticket = (
                db.query(SupportTicket).order_by(SupportTicket.id.desc()).first()
            )
            ticket_id = ticket.id
            self.assertEqual(ticket.status, "OPEN")
        finally:
            db.close()

        self._login("admin", "admin123")
        inbox = self.client.get("/admin/soporte")
        self.assertEqual(inbox.status_code, 200, inbox.text)
        self.assertIn("Marcar resuelta", inbox.text)
        closed = self.client.post(f"/admin/soporte/{ticket_id}/close")
        self.assertEqual(closed.status_code, 303, closed.text)

        db = self.Session()
        try:
            self.assertEqual(db.get(SupportTicket, ticket_id).status, "CLOSED")
        finally:
            db.close()

        reopened = self.client.post(f"/admin/soporte/{ticket_id}/reopen")
        self.assertEqual(reopened.status_code, 303, reopened.text)

        db = self.Session()
        try:
            self.assertEqual(db.get(SupportTicket, ticket_id).status, "OPEN")
        finally:
            db.close()

    def test_non_admin_cannot_close_a_ticket(self):
        self._login("carlos.import")
        db = self.Session()
        try:
            ticket = (
                db.query(SupportTicket).order_by(SupportTicket.id.desc()).first()
            )
            ticket_id = ticket.id
        finally:
            db.close()

        response = self.client.post(f"/admin/soporte/{ticket_id}/close")
        self.assertEqual(response.status_code, 403, response.text)


if __name__ == "__main__":
    unittest.main()
