"""Regresiones de parámetros de consulta opcionales.

Los formularios HTML envían los selects vacíos como ``?campo=``. Estas pruebas
verifican que las rutas toleran ese valor (200) en lugar de responder 422, y que
los filtros de operaciones siguen aplicándose para administradores y para
usuarios no administradores.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "admin123"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.database import Base, engine as app_engine, get_db
from app.main import app
from seed import (
    create_admin,
    generate_alerts,
    seed_catalogs,
    seed_demo_operations,
    seed_users,
)


class QueryParamRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.temp_dir.name) / "tradelab_query_test.db"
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

        cls._override_get_db = staticmethod(override_get_db)
        app.dependency_overrides[get_db] = override_get_db
        cls.client = TestClient(app, follow_redirects=False, raise_server_exceptions=False)
        response = cls.client.post(
            "/login", data={"username": "admin", "password": "admin123"}
        )
        assert response.status_code == 303, response.text

    @classmethod
    def tearDownClass(cls):
        app.dependency_overrides.pop(get_db, None)
        cls.client.close()
        cls.engine.dispose()
        app_engine.dispose()
        cls.temp_dir.cleanup()

    def test_operations_tolerates_empty_company_id(self):
        urls = (
            "/operations?q=&status=&type=&company_id=",
            "/operations?q=importacion&company_id=",
            "/operations?status=PENDING&type=IMPORT&company_id=",
            "/operations?company_id=abc",
            "/operations?company_id=4",
        )
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200, response.text[:400])
                self.assertNotIn("int_parsing", response.text)

    def test_other_empty_operation_id_filters(self):
        urls = (
            "/documents?operation_id=",
            "/invoices?operation_id=",
            "/documents/new?operation_id=",
            "/invoices/new?operation_id=",
            "/shipments/new?operation_id=",
            "/api/documents?operation_id=",
            "/api/invoices?operation_id=",
        )
        for url in urls:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertEqual(response.status_code, 200, response.text[:400])
                self.assertNotIn("int_parsing", response.text)

    def test_login_tolerates_empty_registered(self):
        anonymous = TestClient(app, follow_redirects=False, raise_server_exceptions=False)
        try:
            response = anonymous.get("/login?registered=")
            self.assertEqual(response.status_code, 200, response.text[:400])
            self.assertNotIn("int_parsing", response.text)
        finally:
            anonymous.close()

    def test_non_admin_filters_are_applied(self):
        client = TestClient(app, follow_redirects=False, raise_server_exceptions=False)
        try:
            response = client.post(
                "/login", data={"username": "alfredo1", "password": "demo123"}
            )
            self.assertEqual(response.status_code, 303, response.text[:400])

            response = client.get("/api/operations")
            self.assertEqual(response.status_code, 200)
            operations = response.json()
            self.assertTrue(operations, "alfredo1 debería tener operaciones demo")

            code = operations[0]["code"]
            response = client.get(f"/api/operations?q={code}")
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.json())
            self.assertTrue(all(code in item["code"] for item in response.json()))

            response = client.get("/api/operations?q=ZZZ_NO_EXISTE")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), [])
        finally:
            client.close()


if __name__ == "__main__":
    unittest.main()
