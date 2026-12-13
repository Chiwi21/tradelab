"""Modelos SQLAlchemy del portal International Trade."""

# MAPA DE TABLAS
# - operacion: operations, operation_items, operation_status_history
# - costos: cost_scenarios, cost_scenario_items
# - planificacion: operation_trade_profiles, freight_comparisons
# - usuarios: users, companies
# - catalogos: products, ports, currencies, incoterms, cost_concepts
# - auditoria: audit_logs
# - un valor por operacion: columna
# - varios con historial: tabla
# - calculado: propiedad
# --

from app.models.audit import AuditLog
from app.models.catalog import (
    Category,
    CostConcept,
    Country,
    Currency,
    Incoterm,
    Port,
    Product,
)
from app.models.company import Company
from app.models.costing import CostScenario, CostScenarioItem
from app.models.operation import Operation, OperationItem, OperationStatusHistory
from app.models.user import User
from app.models.portal import SupportMessage, SupportTicket, UserEmail
from app.models.planning import BudgetApproval, OperationTradeProfile, FreightComparison
from app.models.procurement import (
    GoodsReceipt,
    GoodsReceiptItem,
    PurchaseOrder,
    PurchaseOrderItem,
)

__all__ = [
    "AuditLog",
    "Category",
    "Company",
    "CostConcept",
    "CostScenario",
    "CostScenarioItem",
    "Country",
    "Currency",
    "Incoterm",
    "Operation",
    "OperationItem",
    "OperationStatusHistory",
    "Port",
    "Product",
    "User",
    "UserEmail",
    "SupportTicket",
    "SupportMessage",
    "OperationTradeProfile",
    "BudgetApproval",
    "FreightComparison",
    "PurchaseOrder",
    "PurchaseOrderItem",
    "GoodsReceipt",
    "GoodsReceiptItem",
]
