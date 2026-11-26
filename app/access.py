"""Reglas de acceso reutilizables para operaciones y sus registros hijos."""

from __future__ import annotations

from fastapi import HTTPException

from app.constants import ROLE_ADMIN


def ensure_operation_access(operation, user) -> None:
    """Un administrador accede a todo; un usuario solo a sus operaciones."""
    if user.role != ROLE_ADMIN and operation.user_id != user.id:
        raise HTTPException(
            status_code=403, detail="No tiene acceso a esta operación."
        )


def get_accessible_operation(reader, operation_id: int, user):
    """Carga una operación y verifica que el usuario pueda gestionarla.

    Se usa en documentos y embarques: ambos son registros hijos de una
    operación, así que el permiso se hereda de la operación, no del registro.
    """
    operation = reader.get(operation_id)
    if operation is None:
        raise HTTPException(status_code=404, detail="Operación no encontrada.")
    ensure_operation_access(operation, user)
    return operation
