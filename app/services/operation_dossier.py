"""Expediente de planificación: productos, presupuesto y escenarios de costos.

No administra embarques, documentos ni incidencias; el diagnóstico regulatorio
orientativo se presenta en el detalle de la operación por separado.
"""
from __future__ import annotations
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from app.constants import OPERATION_STATUSES, OPERATION_TYPES

ZERO = Decimal("0.00")


def _as_datetime(value: date | datetime | None) -> datetime:
    if value is None:
        return datetime.now()
    return value if isinstance(value, datetime) else datetime.combine(value, datetime.min.time())


def build_summary(operation, checklist=None, profile=None) -> dict[str, Any]:
    """El argumento checklist se mantiene solo para compatibilidad de llamadas antiguas."""
    selected = getattr(operation, "selected_scenario", None)
    if selected is None:
        selected = next((s for s in operation.cost_scenarios if s.is_selected), None)
    return {
        "items": len(operation.items),
        "costs": {
            "budget": Decimal(str(profile.budget or 0)) if profile else ZERO,
            "selected_total": Decimal(str(selected.total or 0)) if selected else None,
            "selected_name": selected.name if selected else None,
            "count": len(operation.cost_scenarios),
        },
    }


def build_health(operation, summary: dict[str, Any]) -> list[dict[str, Any]]:
    costs = summary["costs"]
    return [
        {"label": "Productos", "value": str(summary["items"]),
         "detail": "Ítems registrados para el presupuesto", "tone": "success" if summary["items"] else "warning"},
        {"label": "Presupuesto declarado", "value": f"${costs['budget']:,.2f}",
         "detail": "Dinero previsto por el importador, no ingreso real", "tone": "success" if costs["budget"] > 0 else "warning"},
        {"label": "Escenarios de costo", "value": str(costs["count"]),
         "detail": "Alternativas de costo registradas", "tone": "success" if costs["count"] else "warning"},
        {"label": "Costo seleccionado", "value": f"${costs['selected_total']:,.2f}" if costs["selected_total"] is not None else "Sin seleccionar",
         "detail": costs["selected_name"] or "Compara alternativas antes de comprar",
         "tone": "success" if costs["selected_total"] is not None else "warning"},
    ]


def build_steps(operation, checklist, summary: dict[str, Any]) -> tuple[list[dict], dict]:
    costs = summary["costs"]
    steps = [
        {"label": "Productos registrados", "detail": f"{summary['items']} ítem(s)", "done": summary["items"] > 0},
        {"label": "Presupuesto declarado", "detail": f"${costs['budget']:,.2f}", "done": costs["budget"] > 0},
        {"label": "Escenario de costo seleccionado", "detail": costs["selected_name"] or "Sin seleccionar", "done": costs["selected_total"] is not None},
    ]
    done = sum(step["done"] for step in steps)
    return steps, {"done": done, "total": len(steps), "percent": round(done * 100 / len(steps))}


def build_next_action(operation, checklist=None, summary=None) -> dict[str, Any]:
    if summary is None:
        summary = build_summary(operation)
    oid = operation.id
    if operation.status in ("DONE", "CANCELLED"):
        return {"title": "Operación cerrada", "detail": "No hay acciones pendientes.",
                "url": f"/operations/{oid}", "tone": "success", "cta": "Ver detalle"}
    if summary["items"] == 0:
        return {"title": "Agregar productos", "detail": "Agrega los artículos y sus valores para planificar.",
                "url": f"/operations/{oid}#items", "tone": "warning", "cta": "Agregar producto"}
    if summary["costs"]["budget"] <= 0:
        return {"title": "Definir el presupuesto", "detail": "Indica cuánto dinero tienes disponible para importar.",
                "url": f"/operations/{oid}/edit", "tone": "warning", "cta": "Editar operación"}
    if summary["costs"]["selected_total"] is None:
        return {"title": "Comparar alternativas", "detail": "Compara transporte aéreo, LCL o FCL y selecciona un escenario.",
                "url": f"/operations/{oid}/comparar", "tone": "info", "cta": "Comparar opciones"}
    return {"title": "Revisar estimación y requisitos", "detail": "Confirma aranceles y permisos en fuentes oficiales antes de comprar.",
            "url": f"/operations/{oid}", "tone": "success", "cta": "Ver detalle"}


def build_timeline(operation) -> list[dict[str, Any]]:
    events = []
    def add(at, title, detail="", kind="info"):
        events.append({"at": _as_datetime(at), "title": title, "detail": detail, "kind": kind})
    add(operation.created_at, "Operación creada",
        f"{operation.code} · {OPERATION_TYPES.get(operation.type, operation.type)}", "created")
    for event in operation.status_history:
        if event.from_status is not None:
            add(event.created_at, "Estado: " + OPERATION_STATUSES.get(event.to_status, event.to_status),
                event.note or "", "status")
    for cost in operation.cost_scenarios:
        add(cost.created_at, f"Escenario de costo: {cost.name}", f"Total ${cost.total:,.2f}", "cost")
    events.sort(key=lambda item: item["at"], reverse=True)
    return events


def build_dossier(operation, checklist=None, profile=None) -> dict[str, Any]:
    summary = build_summary(operation, profile=profile)
    steps, progress = build_steps(operation, checklist, summary)
    return {"summary": summary, "health": build_health(operation, summary),
            "next_action": build_next_action(operation, summary=summary), "steps": steps,
            "progress": progress, "timeline": build_timeline(operation),
            "costs_summary": summary["costs"]}
