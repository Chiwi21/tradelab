"""Pruebas de los principios SOLID aplicados en TradeLab.

No usan base de datos: los servicios se construyen con implementaciones falsas
de los protocolos. También se prueba el reemplazo de dependencias de FastAPI.

Ejecutar:
    python -m unittest tests.test_solid -v
"""

from __future__ import annotations

import unittest
from decimal import Decimal
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient
from typing_extensions import get_protocol_members

from app.core.costing import (
    CostCalculator,
    CostCalculatorFactory,
    FixedCostCalculator,
    PercentageCostCalculator,
    PerUnitCostCalculator,
    money,
)
from app.dependencies import get_operation_service
from app.repositories.protocols import OperationReader, OperationWriter
from app.routers import operations as operations_router
from app.schemas import OperationCreate
from app.security import require_login
from app.services.errors import ValidationError
from app.services.operation_service import OperationService


class FakeOperationReader:
    """Implementación en memoria del contrato de lectura (ISP)."""

    def __init__(self, operation=None):
        self.operation = operation

    def list(self, filters=None):
        return [self.operation] if self.operation else []

    def get(self, operation_id):
        if self.operation and self.operation.id == operation_id:
            return self.operation
        return None

    def get_by_code(self, code):
        return self.operation if self.operation and self.operation.code == code else None

    def list_assignable_users(self):
        return [SimpleNamespace(id=2, username="importer")]

    def list_companies(self):
        return [SimpleNamespace(id=1, name="Empresa")]

    def list_ports(self):
        return [SimpleNamespace(id=1), SimpleNamespace(id=2)]

    def list_currencies(self):
        return [SimpleNamespace(id=1, code="USD")]

    def list_incoterms(self):
        return [SimpleNamespace(id=1, code="FOB")]

    def list_products(self):
        return [SimpleNamespace(id=10, sku="SKU-1")]

