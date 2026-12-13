"""Protocolos (interfaces) de los repositorios.

Los servicios dependen de estos contratos, no de SQLAlchemy. Así se cumple
ISP (interfaces pequeñas y enfocadas) y DIP (dependencias hacia abstracciones).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Protocol, Sequence

from app.catalog_specs import CatalogSpec
from app.models import (
    AuditLog,
    BudgetApproval,
    Company,
    CostConcept,
    CostScenario,
    Currency,
    Incoterm,
    Operation,
    OperationItem,
    OperationTradeProfile,
    Port,
    Product,
    PurchaseOrder,
    PurchaseOrderItem,
    User,
)
from app.schemas import (
    CostScenarioItemCreate,
    OperationCreate,
    OperationItemCreate,
    OperationUpdate,
)


@dataclass
class OperationFilters:
    q: str = ""
    status: str = ""
    type: str = ""
    company_id: int | None = None
    user_id: int | None = None


@dataclass
class AuditFilters:
    q: str = ""
    action: str = ""
    entity: str = ""


# PATRON REPOSITORY
class OperationReader(Protocol):
    def list(self, filters: OperationFilters | None = None) -> Sequence[Operation]: ...
    def get(self, operation_id: int) -> Operation | None: ...
    def get_by_code(self, code: str) -> Operation | None: ...
    def list_assignable_users(self) -> Sequence[User]: ...
    def list_companies(self) -> Sequence[Company]: ...
    def list_ports(self) -> Sequence[Port]: ...
    def list_currencies(self) -> Sequence[Currency]: ...
    def list_incoterms(self) -> Sequence[Incoterm]: ...
    def list_products(self) -> Sequence[Product]: ...
    def list_cost_concepts(self) -> Sequence[CostConcept]: ...
    def list_for_user(self, user_id: int) -> Sequence[Operation]: ...


class OperationWriter(Protocol):
    def create(
        self,
        data: OperationCreate,
        changed_by_id: int | None = None,
        commit: bool = True,
    ) -> Operation: ...
    def update(
        self,
        operation_id: int,
        data: OperationUpdate,
        changed_by_id: int | None = None,
        commit: bool = True,
    ) -> Operation: ...
    def delete(self, operation_id: int, commit: bool = True) -> None: ...
    def add_item(
        self, operation_id: int, data: OperationItemCreate, commit: bool = True
    ) -> OperationItem: ...
    def remove_item(
        self, operation_id: int, item_id: int, commit: bool = True
    ) -> None: ...
    def change_status(
        self,
        operation_id: int,
        new_status: str,
        changed_by_id: int | None,
        note: str | None = None,
        commit: bool = True,
    ) -> Operation: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...


# --


class CatalogRepository(Protocol):
    def list(self, spec: CatalogSpec, q: str = "") -> Sequence[Any]: ...
    def get(self, spec: CatalogSpec, entity_id: int) -> Any | None: ...
    def save(self, spec: CatalogSpec, values: dict[str, Any], entity_id: int | None = None) -> Any: ...
    def delete(self, spec: CatalogSpec, entity_id: int) -> None: ...
    def options(self, source: str) -> list[tuple[str, str]]: ...
    def count(self, spec: CatalogSpec) -> int: ...


class CostRepository(Protocol):
    def list_by_operation(self, operation_id: int) -> Sequence[CostScenario]: ...
    def get(self, scenario_id: int) -> CostScenario | None: ...
    def concept_by_code(self, code: str) -> CostConcept | None: ...
    def create(self, operation_id: int, name: str, description: str | None) -> CostScenario: ...
    def create_with_items(
        self, operation_id: int, name: str, description: str | None, lines: Any
    ) -> CostScenario: ...
    def add_item(self, scenario_id: int, data: CostScenarioItemCreate, amount: Any, sort_order: int) -> CostScenario: ...
    def delete_item(self, item_id: int) -> CostScenario | None: ...
    def select(self, scenario_id: int) -> CostScenario: ...
    def delete(self, scenario_id: int) -> None: ...
    def product_subtotal(self, operation_id: int) -> Any: ...


class BudgetRepository(Protocol):
    def get_profile_by_operation(
        self, operation_id: int
    ) -> OperationTradeProfile | None: ...
    def current_status(self, profile_id: int) -> str: ...
    def history(self, profile_id: int) -> Sequence[BudgetApproval]: ...
    def add(
        self,
        profile_id: int,
        from_status: str | None,
        to_status: str,
        actor_id: int | None,
        note: str | None,
        commit: bool = True,
    ) -> BudgetApproval: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...


class PurchaseOrderRepository(Protocol):
    def get_operation(self, operation_id: int) -> Operation | None: ...
    def get(self, order_id: int) -> PurchaseOrder | None: ...
    def list_for_operation(self, operation_id: int) -> Sequence[PurchaseOrder]: ...
    def create_from_operation(
        self,
        operation_id: int,
        supplier_name: str,
        expected_date: Any | None,
        notes: str | None,
        actor_id: int | None,
        commit: bool = True,
    ) -> PurchaseOrder: ...
    def change_status(
        self,
        order_id: int,
        new_status: str,
        actor_id: int | None,
        commit: bool = True,
    ) -> PurchaseOrder: ...
    def receive(
        self,
        order_id: int,
        quantities: dict[int, Any],
        actor_id: int | None,
        notes: str | None,
        commit: bool = True,
    ) -> PurchaseOrder: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...


class AuditRepository(Protocol):
    def log(
        self,
        user_id: int | None,
        action: str,
        entity: str,
        entity_id: int | None = None,
        detail: str | None = None,
        commit: bool = True,
    ) -> AuditLog: ...
    def commit(self) -> None: ...
    def rollback(self) -> None: ...
    def list(self, filters: AuditFilters | None = None, limit: int = 200) -> Sequence[AuditLog]: ...


class DashboardRepository(Protocol):
    def summary(self, user_id: int | None = None) -> dict[str, Any]: ...
    def operations_by_status(self, user_id: int | None = None) -> list[dict[str, Any]]: ...
    def operations_by_type(self, user_id: int | None = None) -> list[dict[str, Any]]: ...
    def recent_operations(
        self, limit: int = 6, user_id: int | None = None
    ) -> Sequence[Operation]: ...
    def top_products(
        self, limit: int = 5, user_id: int | None = None
    ) -> list[dict[str, Any]]: ...
