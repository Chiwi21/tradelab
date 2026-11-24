"""Utilidades compartidas para parámetros de consulta (query params)."""

from __future__ import annotations


def optional_int(value: str | None) -> int | None:
    """Convierte un query param de texto a entero, tolerando vacío o basura.

    Los formularios HTML envían los selects vacíos como ``?campo=``. Si la
    ruta declara ``int | None``, FastAPI intenta parsear ``""`` y responde 422
    antes de ejecutar el handler. Esta función convierte ``""`` (y cualquier
    valor no numérico) en ``None`` para que el filtro simplemente se ignore.
    """
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
