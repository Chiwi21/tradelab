"""Actualización automática de alertas después de un cambio en la operación.

Las alertas son datos derivados: se recalculan para la operación afectada
cuando cambian sus ítems, documentos, embarque, estado o facturación. Así el
módulo de alertas deja de depender de que alguien pulse "Generar" y pasa a
reflejar el estado real del expediente.

El recálculo ocurre *después* de confirmar el cambio principal. Si falla, se
registra en el log y no se revierte la acción del usuario.
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.repositories import (
    SqlAlchemyAlertRepository,
    SqlAlchemyBillingRepository,
    SqlAlchemyDocumentRepository,
    SqlAlchemyLogisticsRepository,
    SqlAlchemyOperationRepository,
)
from app.services.alert_service import AlertService

logger = logging.getLogger(__name__)


def refresh_operation_alerts(db: Session, operation_id: int) -> None:
    try:
        service = AlertService(
            repository=SqlAlchemyAlertRepository(db),
            operations=SqlAlchemyOperationRepository(db),
            documents=SqlAlchemyDocumentRepository(db),
            billing=SqlAlchemyBillingRepository(db),
            logistics=SqlAlchemyLogisticsRepository(db),
        )
        service.generate_for_operation(operation_id)
    except Exception:
        db.rollback()
        logger.warning(
            "No se pudieron recalcular las alertas de la operación %s",
            operation_id,
            exc_info=True,
        )
