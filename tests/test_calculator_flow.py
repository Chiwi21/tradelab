"""Pruebas de conexión entre calculadora, operación y escenarios de costo."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

os.environ["ADMIN_USERNAME"] = "admin"
os.environ["ADMIN_PASSWORD"] = "admin123"

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.costing import money
from app.core.freight_estimator import compare_freight
from app.database import Base, get_db
from app.main import app
from app.models import CostScenario, FreightComparison, Operation, User
from app.services.freight_conversion import build_cost_lines
from seed import (
    create_admin,
    generate_alerts,
    seed_catalogs,
    seed_demo_operations,
    seed_users,
)

FREIGHT_FORM = {
    "name": "Aéreo express",
    "mode": "AIR",
    "quantity": "100",
    "unit_price": "10",
    "budget": "5000",
    "packages": "10",
    "weight_kg": "5",
    "length_cm": "50",
    "width_cm": "40",
    "height_cm": "30",
    "freight_rate": "6",
    "minimum_freight": "0",
    "freight_surcharges": "50",
    "origin_charges": "100",
    "insurance_pct": "1",
    "insurance_amount": "",
    "duty_pct": "10",
    "fodinfa_pct": "0.5",
    "vat_pct": "15",
    "ice": "0",
    "isd": "0",
    "destination_charges": "200",
    "broker": "150",
    "delivery": "100",
    "other": "50",
    "transit_days": "5",
}


class FreightConversionRuleTests(unittest.TestCase):
    def test_air_scenario_uses_air_freight_concept(self):
        inputs = dict(FREIGHT_FORM)
        result = compare_freight(inputs)
        codes = {line["concept_code"] for line in build_cost_lines(result, inputs)}
        self.assertIn("FLETE_AER", codes)
        self.assertNotIn("FLETE_MAR", codes)

    def test_zero_lines_are_omitted(self):
        inputs = dict(FREIGHT_FORM, duty_pct="0", fodinfa_pct="0", ice="0", isd="0")
        result = compare_freight(inputs)
        codes = {line["concept_code"] for line in build_cost_lines(result, inputs)}
        self.assertNotIn("ARANCEL", codes)
        self.assertNotIn("FODINFA", codes)
        self.assertNotIn("ICE", codes)
        self.assertNotIn("ISD", codes)

    def test_converted_lines_add_up_to_freight_total(self):
        inputs = dict(FREIGHT_FORM)
        result = compare_freight(inputs)
        lines = build_cost_lines(result, inputs)
        total = sum(
            (
                money(
                    Decimal(str(line["rate"]))
                    * Decimal(str(line["base_amount"]))
                    / 100
                )
                if line["calculation_type"] == "PERCENTAGE"
                else money(Decimal(str(line["rate"])))
            )
            for line in lines
        )
        self.assertEqual(total, result["total"])


class PrefillAndConversionIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.temp_dir.name) / "tradelab_flow_test.db"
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
            self.assertIsNotNone(operation)
            return operation.id
        finally:
            db.close()

    def test_calculator_result_links_to_prefilled_operation(self):
        self._login("carlos.import", "demo123")
        response = self.client.post(
            "/herramientas/calculadora",
            data={
                "budget": "10000",
                "quantity": "1000",
                "unit_price": "5",
                "origin_charges": "0",
                "freight": "1000",
                "insurance_pct": "1",
                "insurance_amount": "",
                "duty_pct": "10",
                "fodinfa_pct": "0.5",
                "vat_pct": "15",
                "ice": "0",
                "isd": "0",
                "destination_charges": "200",
                "broker": "150",
                "delivery": "100",
                "other": "50",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("/operations/new?project_quantity=1000", response.text)
        self.assertIn("Convertir en operación", response.text)

    def test_new_operation_form_accepts_prefill(self):
        self._login("carlos.import", "demo123")
        response = self.client.get(
            "/operations/new?project_quantity=1000&project_unit_price=5&project_budget=10000"
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn('value="1000"', response.text)
        self.assertIn('value="5"', response.text)
        self.assertIn('value="10000"', response.text)
        self.assertIn("Datos precargados desde la calculadora", response.text)

    def test_new_operation_form_ignores_invalid_prefill(self):
        self._login("carlos.import", "demo123")
        response = self.client.get(
            "/operations/new?project_quantity=abc&project_unit_price=-5&project_budget="
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn("Datos precargados desde la calculadora", response.text)

    def test_freight_scenario_converts_into_cost_scenario_once(self):
        self._login("carlos.import", "demo123")
        operation_id = self._operation_id("carlos.import")

        created = self.client.post(
            f"/operations/{operation_id}/comparar", data=FREIGHT_FORM
        )
        self.assertEqual(created.status_code, 303, created.text)

        db = self.Session()
        try:
            freight = (
                db.query(FreightComparison)
                .filter_by(operation_id=operation_id)
                .order_by(FreightComparison.id.desc())
                .first()
            )
            self.assertIsNotNone(freight)
            freight_id = freight.id
            expected_total = compare_freight(json.loads(freight.inputs_json))["total"]
        finally:
            db.close()

        response = self.client.post(
            f"/operations/{operation_id}/comparar/{freight_id}/convert"
        )
        self.assertEqual(response.status_code, 303, response.text)
        self.assertTrue(response.headers["location"].endswith("#costos"))

        db = self.Session()
        try:
            scenarios = (
                db.query(CostScenario).filter_by(operation_id=operation_id).all()
            )
            converted = [
                scenario
                for scenario in scenarios
                if scenario.description
                and scenario.description.startswith(
                    "Convertido desde el comparador de transporte"
                )
            ]
            self.assertEqual(len(converted), 1)
            self.assertGreater(len(converted[0].items), 0)
            self.assertEqual(converted[0].total, expected_total)
        finally:
            db.close()

        again = self.client.post(
            f"/operations/{operation_id}/comparar/{freight_id}/convert"
        )
        self.assertEqual(again.status_code, 303, again.text)

        db = self.Session()
        try:
            count = (
                db.query(CostScenario)
                .filter_by(operation_id=operation_id)
                .filter(
                    CostScenario.description.like(
                        "Convertido desde el comparador de transporte%"
                    )
                )
                .count()
            )
            self.assertEqual(count, 1)
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
