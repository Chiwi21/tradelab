"""Análisis de presupuestos declarados: no son ventas ni ingresos de la plataforma.

Agrupamos el presupuesto ACTUAL de cada perfil por fecha de creación de su
operación. Si alguien edita el importe, cambia la serie histórica; esto no es
un libro contable ni un registro de flujos de efectivo.
"""
from __future__ import annotations
from collections import defaultdict
from datetime import date
from decimal import Decimal
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Operation, OperationTradeProfile, User

ZERO = Decimal("0.00")


def _month_shift(year: int, month: int, delta: int) -> tuple[int, int]:
    value = year * 12 + (month - 1) + delta
    return value // 12, value % 12 + 1


def budget_overview(db: Session, months: int = 12, today: date | None = None) -> dict:
    """Snapshot de presupuesto por mes; cero/ausente no cuenta como monto."""
    today = today or date.today()
    months = max(3, min(int(months), 24))
    start_year, start_month = _month_shift(today.year, today.month, -(months - 1))
    month_keys = [f"{y:04d}-{m:02d}" for y,m in (_month_shift(start_year,start_month,i) for i in range(months))]
    grouped = defaultdict(lambda: ZERO)
    counts = defaultdict(int)
    owners: set[int] = set()
    rows = db.execute(
        select(Operation.id, Operation.user_id, Operation.created_at, OperationTradeProfile.budget)
        .join(OperationTradeProfile, OperationTradeProfile.operation_id == Operation.id)
        .where(Operation.type == 'IMPORT')
    ).all()
    # No deduplicar importadores sumando presupuesto: cada operación es un
    # proyecto separado, aunque pertenezcan a la misma persona.
    total = ZERO
    with_budget = 0
    for op_id, user_id, created_at, budget in rows:
        amount = Decimal(str(budget or 0))
        if amount <= 0:
            continue
        total += amount
        with_budget += 1
        if user_id is not None:
            owners.add(user_id)
        if created_at:
            k = created_at.strftime('%Y-%m')
            if k in month_keys:
                grouped[k] += amount
                counts[k] += 1
    max_value = max((grouped[k] for k in month_keys), default=ZERO)
    cumulative = ZERO
    series = []
    for key in month_keys:
        monthly = grouped[key]
        cumulative += monthly
        series.append({
            'month': key,
            'amount': monthly,
            'operations': counts[key],
            'percent': float(monthly * 100 / max_value) if max_value else 0,
            'cumulative': cumulative,
        })
    return {
        'total': total,
        'operations_with_budget': with_budget,
        'distinct_importers': len(owners),
        'average_budget': total / with_budget if with_budget else ZERO,
        'series': series,
        'period_label': f'{months} meses',
    }
