"""Reemplaza los enlaces ficticios de los documentos por el enlace de demostración.

Los documentos sembrados antes apuntaban a `docs.tradelab.example`, un dominio
reservado que no existe. Este script es idempotente: solo cambia las URLs que
todavía son ficticias y deja intactos los enlaces reales que haya escrito un
usuario.

Uso:
    python fix_document_links.py
"""

from __future__ import annotations

from app.constants import DEMO_DOCUMENT_URL
from app.database import SessionLocal
from app.models import Document


def main() -> None:
    with SessionLocal() as db:
        documents = db.query(Document).all()
        updated = 0
        for document in documents:
            is_fake = not document.file_url or ".example" in document.file_url
            if is_fake and document.file_url != DEMO_DOCUMENT_URL:
                document.file_url = DEMO_DOCUMENT_URL
                updated += 1
        db.commit()
        print(
            f"{updated} de {len(documents)} documentos actualizados a "
            f"{DEMO_DOCUMENT_URL}"
        )


if __name__ == "__main__":
    main()
