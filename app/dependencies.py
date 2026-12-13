"""Proveedores de dependencias (DIP + ISP).

Los routers piden interfaces; estas funciones entregan implementaciones
concretas. En pruebas se reemplazan con ``app.dependency_overrides``.
"""

from __future__ import annotations

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.repositories import (
    SqlAlchemyAuditRepository,
    SqlAlchemyBudgetRepository,
    SqlAlchemyCatalogRepository,
    SqlAlchemyCostRepository,
    SqlAlchemyDashboardRepository,
    SqlAlchemyOperationRepository,
    SqlAlchemyPurchaseOrderRepository,
)
from app.repositories.protocols import (
    AuditRepository,
    BudgetRepository,
    CatalogRepository,
    CostRepository,
    DashboardRepository,
    OperationReader,
    OperationWriter,
    PurchaseOrderRepository,
)
from app.services import (
    AuditService,
    BudgetService,
    CatalogService,
    CostService,
    DashboardService,
    OperationService,
    ProcurementService,
)


# ---------------------------------------------------------------------------
# Auditoría
# ---------------------------------------------------------------------------
def get_audit_repository(db: Session = Depends(get_db)) -> AuditRepository:
    return SqlAlchemyAuditRepository(db)


def get_audit_service(
    repository: AuditRepository = Depends(get_audit_repository),
) -> AuditService:
    return AuditService(repository)


# ---------------------------------------------------------------------------
# Operaciones
# ---------------------------------------------------------------------------
# PATRON REPOSITORY
def get_operation_repository(db: Session = Depends(get_db)) -> SqlAlchemyOperationRepository:
    return SqlAlchemyOperationRepository(db)


def get_operation_reader(
    repository: SqlAlchemyOperationRepository = Depends(get_operation_repository),
) -> OperationReader:
    """Entrega la implementación concreta que consume la interfaz de lectura."""
    return repository


def get_operation_writer(
    repository: SqlAlchemyOperationRepository = Depends(get_operation_repository),
) -> OperationWriter:
    return repository


def get_operation_service(
    reader: OperationReader = Depends(get_operation_reader),
    writer: OperationWriter = Depends(get_operation_writer),
    audit: AuditService = Depends(get_audit_service),
) -> OperationService:
    return OperationService(reader, writer, audit)


# --


# ---------------------------------------------------------------------------
# Presupuestos
# ---------------------------------------------------------------------------
def get_budget_repository(db: Session = Depends(get_db)) -> BudgetRepository:
    return SqlAlchemyBudgetRepository(db)


def get_budget_service(
    repository: BudgetRepository = Depends(get_budget_repository),
    audit: AuditService = Depends(get_audit_service),
) -> BudgetService:
    return BudgetService(repository, audit)


# ---------------------------------------------------------------------------
# Compras
# ---------------------------------------------------------------------------
def get_purchase_order_repository(
    db: Session = Depends(get_db),
) -> PurchaseOrderRepository:
    return SqlAlchemyPurchaseOrderRepository(db)


def get_procurement_service(
    repository: PurchaseOrderRepository = Depends(get_purchase_order_repository),
    audit: AuditService = Depends(get_audit_service),
) -> ProcurementService:
    return ProcurementService(repository, audit)


# ---------------------------------------------------------------------------
# Catálogos
# ---------------------------------------------------------------------------
def get_catalog_repository(db: Session = Depends(get_db)) -> CatalogRepository:
    return SqlAlchemyCatalogRepository(db)


def get_catalog_service(
    repository: CatalogRepository = Depends(get_catalog_repository),
) -> CatalogService:
    return CatalogService(repository)


# ---------------------------------------------------------------------------
# Costos
# ---------------------------------------------------------------------------
def get_cost_repository(db: Session = Depends(get_db)) -> CostRepository:
    return SqlAlchemyCostRepository(db)


def get_cost_service(
    repository: CostRepository = Depends(get_cost_repository),
) -> CostService:
    return CostService(repository)


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------
def get_dashboard_repository(db: Session = Depends(get_db)) -> DashboardRepository:
    return SqlAlchemyDashboardRepository(db)


def get_dashboard_service(
    repository: DashboardRepository = Depends(get_dashboard_repository),
) -> DashboardService:
    return DashboardService(repository)
