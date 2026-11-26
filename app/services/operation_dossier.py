"""Expediente digital de una operación.

Construye una vista de solo lectura que conecta los módulos existentes:
operación, documentos, escenarios de costo, embarque, facturación, pagos y
alertas. No escribe en la base ni duplica reglas de negocio: solo resume lo
que ya está registrado y propone la siguiente acción.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from app.constants import (
    OPERATION_STATUSES,
    OPERATION_TYPES,
    PAYMENT_METHODS,
    SHIPMENT_STATUSES,
)

ZERO = Decimal("0")


def _as_datetime(value: date | datetime | None) -> datetime:
    """Normaliza fechas y datetimes para poder ordenar la línea de tiempo."""
    if value is None:
        return datetime.now()
    if isinstance(value, datetime):
        return value
    return datetime.combine(value, datetime.min.time())


def _money(value: Decimal | int | None) -> Decimal:
    return value if value is not None else ZERO


def build_summary(operation, checklist) -> dict[str, Any]:
    """Resume documentos, alertas, facturación y embarque de la operación."""
    required = [entry for entry in checklist if entry.document_type.is_required]
    approved = [entry for entry in required if entry.is_complete]
    open_alerts = [alert for alert in operation.alerts if alert.status == "OPEN"]
    critical_alerts = [alert for alert in open_alerts if alert.severity == "CRITICAL"]
    warning_alerts = [alert for alert in open_alerts if alert.severity != "CRITICAL"]

    invoices = list(operation.invoices)
    invoiced = sum((_money(invoice.total) for invoice in invoices), ZERO)
    paid = sum((_money(invoice.paid_amount) for invoice in invoices), ZERO)
    balance = sum((_money(invoice.balance) for invoice in invoices), ZERO)
    overdue = [invoice for invoice in invoices if invoice.is_overdue]

    shipment = operation.shipment
    if shipment is None:
        shipment_label = "Sin embarque registrado"
    else:
        eta = shipment.estimated_arrival.isoformat() if shipment.estimated_arrival else "sin fecha"
        status = SHIPMENT_STATUSES.get(shipment.status, shipment.status)
        shipment_label = f"{status} · ETA {eta}"

    return {
        "items": len(operation.items),
        "documents": {
            "required": len(required),
            "approved": len(approved),
            "pending": len(required) - len(approved),
        },
        "alerts": {
            "open": len(open_alerts),
            "critical": len(critical_alerts),
            "warning": len(warning_alerts),
        },
        "billing": {
            "count": len(invoices),
            "invoiced": invoiced,
            "paid": paid,
            "balance": balance,
            "overdue": len(overdue),
        },
        "shipment": {
            "exists": shipment is not None,
            "label": shipment_label,
        },
    }


def build_health(operation, summary: dict[str, Any]) -> list[dict[str, Any]]:
    """Cuatro indicadores legibles, sin puntajes inventados."""
    documents = summary["documents"]
    alerts = summary["alerts"]
    billing = summary["billing"]
    shipment = summary["shipment"]

    if documents["required"] == 0:
        documents_value = "Sin requisitos"
        documents_detail = "No hay documentos obligatorios configurados"
        documents_tone = "success"
    else:
        documents_value = f"{documents['approved']} / {documents['required']}"
        documents_detail = (
            "Todos aprobados"
            if documents["pending"] == 0
            else f"{documents['pending']} pendientes"
        )
        documents_tone = "success" if documents["pending"] == 0 else "warning"

    if not shipment["exists"]:
        shipment_value = "Sin embarque"
        shipment_detail = "Aún no se registró el embarque"
        shipment_tone = "danger"
    else:
        shipment_value = shipment["label"]
        shipment_detail = "Seguimiento logístico"
        shipment_tone = "success" if operation.shipment.status == "DELIVERED" else "warning"

    if billing["overdue"]:
        billing_tone = "danger"
    elif billing["count"] == 0 or billing["balance"] > 0:
        billing_tone = "warning"
    else:
        billing_tone = "success"

    if alerts["critical"]:
        alerts_tone = "danger"
    elif alerts["open"]:
        alerts_tone = "warning"
    else:
        alerts_tone = "success"

    return [
        {
            "label": "Documentación",
            "value": documents_value,
            "detail": documents_detail,
            "tone": documents_tone,
        },
        {
            "label": "Logística",
            "value": shipment_value,
            "detail": shipment_detail,
            "tone": shipment_tone,
        },
        {
            "label": "Finanzas",
            "value": f"Saldo ${billing['balance']:,.2f}",
            "detail": (
                f"Facturado ${billing['invoiced']:,.2f} · "
                f"Pagado ${billing['paid']:,.2f}"
            ),
            "tone": billing_tone,
        },
        {
            "label": "Riesgo",
            "value": f"{alerts['open']} abiertas",
            "detail": (
                f"{alerts['critical']} críticas · "
                f"{alerts['warning']} advertencias"
            ),
            "tone": alerts_tone,
        },
    ]


def build_steps(operation, checklist, summary: dict[str, Any]) -> tuple[list[dict], dict]:
    """Hitos verificables del expediente y su avance."""
    documents = summary["documents"]
    billing = summary["billing"]
    alerts = summary["alerts"]

    steps = [
        {
            "label": "Productos registrados",
            "detail": f"{summary['items']} ítem(s)",
            "done": summary["items"] > 0,
        },
        {
            "label": "Documentos obligatorios aprobados",
            "detail": (
                "Sin requisitos"
                if documents["required"] == 0
                else f"{documents['approved']} / {documents['required']} aprobados"
            ),
            "done": documents["required"] == 0 or documents["pending"] == 0,
        },
        {
            "label": "Embarque registrado",
            "detail": summary["shipment"]["label"],
            "done": summary["shipment"]["exists"],
        },
        {
            "label": "Factura emitida",
            "detail": (
                f"{billing['count']} factura(s)"
                if billing["count"]
                else "Sin facturas"
            ),
            "done": billing["count"] > 0,
        },
        {
            "label": "Factura pagada",
            "detail": (
                "Pagada"
                if billing["count"] and billing["balance"] <= 0
                else f"Saldo ${billing['balance']:,.2f}"
                if billing["count"]
                else "Sin factura"
            ),
            "done": billing["count"] > 0 and billing["balance"] <= 0,
        },
        {
            "label": "Sin alertas críticas",
            "detail": (
                "Sin alertas críticas"
                if alerts["critical"] == 0
                else f"{alerts['critical']} crítica(s)"
            ),
            "done": alerts["critical"] == 0,
        },
    ]
    done = sum(1 for step in steps if step["done"])
    return steps, {
        "done": done,
        "total": len(steps),
        "percent": round(done * 100 / len(steps)),
    }


def build_next_action(operation, checklist, summary: dict[str, Any]) -> dict[str, Any]:
    """Una sola acción recomendada, con reglas deterministas y explicables."""
    if operation.status in ("DONE", "CANCELLED"):
        return {
            "title": "Operación cerrada",
            "detail": "No hay acciones pendientes en esta operación.",
            "url": f"/operations/{operation.id}",
            "tone": "success",
            "cta": "Ver detalle",
        }

    if summary["items"] == 0:
        return {
            "title": "Agregar productos",
            "detail": (
                "La operación todavía no tiene ítems. Agrega al menos uno para "
                "calcular el costo y activar el resto del flujo."
            ),
            "url": f"/operations/{operation.id}#items",
            "tone": "warning",
            "cta": "Agregar producto",
        }

    missing = [
        entry
        for entry in checklist
        if entry.document_type.is_required and not entry.is_complete
    ]
    if missing:
        entry = missing[0]
        if entry.document is None:
            return {
                "title": f"Registrar {entry.document_type.name}",
                "detail": "Es un documento obligatorio y aún no está registrado.",
                "url": f"/documents/new?operation_id={operation.id}",
                "tone": "warning",
                "cta": "Registrar documento",
            }
        return {
            "title": f"Corregir {entry.document_type.name}",
            "detail": "El documento no está aprobado o está vencido.",
            "url": f"/documents/{entry.document.id}/edit",
            "tone": "danger",
            "cta": "Revisar documento",
        }

    if summary["alerts"]["critical"]:
        alert = next(
            alert
            for alert in operation.alerts
            if alert.status == "OPEN" and alert.severity == "CRITICAL"
        )
        return {
            "title": f"Resolver alerta: {alert.title}",
            "detail": alert.message,
            "url": f"/operations/{operation.id}#alertas",
            "tone": "danger",
            "cta": "Ver alerta",
        }

    if not summary["shipment"]["exists"]:
        return {
            "title": "Registrar embarque",
            "detail": (
                "Los documentos obligatorios están completos. Falta registrar "
                "el embarque para continuar el seguimiento."
            ),
            "url": f"/operations/{operation.id}#embarque",
            "tone": "info",
            "cta": "Registrar embarque",
        }

    shipment = operation.shipment
    if (
        shipment.estimated_arrival
        and shipment.estimated_arrival < date.today()
        and shipment.status not in ("DELIVERED", "CANCELLED")
    ):
        return {
            "title": "Actualizar embarque",
            "detail": (
                f"La llegada estimada era {shipment.estimated_arrival.isoformat()} "
                "y el embarque sigue en curso."
            ),
            "url": f"/shipments/{shipment.id}/edit",
            "tone": "warning",
            "cta": "Actualizar embarque",
        }

    if summary["billing"]["count"] == 0:
        return {
            "title": "Emitir factura",
            "detail": "La operación no tiene facturas registradas.",
            "url": f"/invoices/new?operation_id={operation.id}",
            "tone": "info",
            "cta": "Emitir factura",
        }

    overdue = [invoice for invoice in operation.invoices if invoice.is_overdue]
    if overdue:
        invoice = overdue[0]
        return {
            "title": f"Registrar pago de {invoice.number}",
            "detail": (
                f"La factura está vencida y mantiene un saldo de "
                f"${invoice.balance:,.2f}."
            ),
            "url": f"/invoices/{invoice.id}",
            "tone": "danger",
            "cta": "Abrir factura",
        }

    if summary["billing"]["balance"] > 0:
        invoice = next(
            invoice for invoice in operation.invoices if invoice.balance > 0
        )
        return {
            "title": f"Registrar pago de {invoice.number}",
            "detail": f"Saldo pendiente: ${invoice.balance:,.2f}.",
            "url": f"/invoices/{invoice.id}",
            "tone": "warning",
            "cta": "Abrir factura",
        }

    return {
        "title": "Operación lista para cierre",
        "detail": (
            "Documentos, embarque y facturación están completos. Revisa el "
            "expediente y cierra la operación."
        ),
        "url": f"/operations/{operation.id}",
        "tone": "success",
        "cta": "Ver detalle",
    }


def build_timeline(operation) -> list[dict[str, Any]]:
    """Une los movimientos de todos los módulos en una sola línea de tiempo."""
    events: list[dict[str, Any]] = []

    def add(at, title: str, detail: str = "", kind: str = "info") -> None:
        events.append(
            {
                "at": _as_datetime(at),
                "title": title,
                "detail": detail,
                "kind": kind,
            }
        )

    add(
        operation.created_at,
        "Operación creada",
        f"{operation.code} · {OPERATION_TYPES.get(operation.type, operation.type)}",
        "created",
    )

    for entry in operation.status_history:
        # El primer registro repite la creación de la operación.
        if entry.from_status is None:
            continue
        detail_parts = []
        if entry.changed_by:
            detail_parts.append(entry.changed_by.username)
        if entry.note:
            detail_parts.append(entry.note)
        add(
            entry.created_at,
            f"Estado: {OPERATION_STATUSES.get(entry.to_status, entry.to_status)}",
            " · ".join(detail_parts),
            "status",
        )

    for scenario in operation.cost_scenarios:
        add(
            scenario.created_at,
            f"Escenario de costo: {scenario.name}",
            f"Total ${scenario.total:,.2f}",
            "cost",
        )

    for document in operation.documents:
        add(
            document.created_at,
            f"Documento registrado: {document.name}",
            f"{document.document_type.name} · {document.status}",
            "document",
        )
        if document.updated_at and document.updated_at > document.created_at:
            add(
                document.updated_at,
                f"Documento actualizado: {document.name}",
                f"Estado {document.status}",
                "document",
            )

    if operation.shipment:
        shipment = operation.shipment
        carrier = shipment.carrier.name if shipment.carrier else "Sin transportista"
        add(
            shipment.created_at,
            "Embarque registrado",
            f"{carrier} · {SHIPMENT_STATUSES.get(shipment.status, shipment.status)}",
            "shipment",
        )
        if shipment.updated_at and shipment.updated_at > shipment.created_at:
            add(
                shipment.updated_at,
                "Embarque actualizado",
                f"Estado {SHIPMENT_STATUSES.get(shipment.status, shipment.status)}",
                "shipment",
            )

    for invoice in operation.invoices:
        add(
            invoice.created_at,
            f"Factura emitida: {invoice.number}",
            f"Total ${invoice.total:,.2f}",
            "invoice",
        )
        for payment in invoice.payments:
            add(
                payment.created_at,
                f"Pago registrado: ${payment.amount:,.2f}",
                f"{invoice.number} · {PAYMENT_METHODS.get(payment.method, payment.method)}",
                "payment",
            )

    for alert in operation.alerts:
        add(alert.created_at, f"Alerta generada: {alert.title}", alert.message, "alert")
        if alert.resolved_at:
            add(
                alert.resolved_at,
                f"Alerta resuelta: {alert.title}",
                "Cerrada",
                "alert",
            )

    events.sort(key=lambda event: event["at"], reverse=True)
    return events


def build_dossier(operation, checklist) -> dict[str, Any]:
    """Punto de entrada: todo lo que la plantilla necesita, sin tocar la base."""
    summary = build_summary(operation, checklist)
    steps, progress = build_steps(operation, checklist, summary)
    return {
        "summary": summary,
        "health": build_health(operation, summary),
        "next_action": build_next_action(operation, checklist, summary),
        "steps": steps,
        "progress": progress,
        "timeline": build_timeline(operation),
        "documents_summary": summary["documents"],
        "shipment_summary": summary["shipment"],
        "billing_summary": summary["billing"],
        "alerts_summary": summary["alerts"],
    }
