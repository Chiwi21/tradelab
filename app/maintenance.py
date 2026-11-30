"""Reparaciones idempotentes que se ejecutan al arrancar la aplicación.

Se ejecutan desde `app.main` y no dependen del comando de arranque del host,
así que también corrigen instalaciones desplegadas con un start command
propio (por ejemplo, `uvicorn` directo sin `prepare_production.py`).
"""

from __future__ import annotations

import logging

from sqlalchemy import update

from app.constants import DEMO_DOCUMENT_URL
from app.database import SessionLocal
from app.models import Document

logger = logging.getLogger(__name__)


def repair_demo_document_links() -> int:
    """Reemplaza los enlaces ficticios `*.example` por el documento de ejemplo.

    Idempotente: cuando ya no quedan enlaces ficticios no modifica nada, y
    respeta cualquier URL real que haya escrito un usuario.
    """
    try:
        with SessionLocal() as db:
            result = db.execute(
                update(Document)
                .where(Document.file_url.like("%.example%"))
                .values(file_url=DEMO_DOCUMENT_URL)
            )
            db.commit()
            repaired = result.rowcount or 0
    except Exception:  # pragma: no cover - nunca debe impedir el arranque
        logger.warning("No se pudieron reparar los enlaces demo", exc_info=True)
        return 0
    if repaired:
        logger.info("Documentos demo reenlazados al arrancar: %s", repaired)
    return repaired
