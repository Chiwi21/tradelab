from __future__ import annotations

from decimal import Decimal

from app.constants import (
    BUDGET_APPROVED,
    BUDGET_DRAFT,
    BUDGET_REJECTED,
    BUDGET_SUBMITTED,
)
from app.repositories.protocols import BudgetRepository
from app.services.audit_service import AuditService
from app.services.errors import NotFoundError, ValidationError


class BudgetService:
    """Aprueba o rechaza el presupuesto declarado de una operación."""

    def __init__(self, repository: BudgetRepository, audit: AuditService):
        self.repository = repository
        self.audit = audit

    def _profile(self, operation_id: int):
        profile = self.repository.get_profile_by_operation(operation_id)
        if profile is None:
            raise NotFoundError("La operación no tiene presupuesto declarado.")
        return profile

    def status(self, operation_id: int) -> str:
        return self.repository.current_status(self._profile(operation_id).id)

    def submit(
        self,
        operation_id: int,
        actor_id: int | None,
        note: str | None = None,
        commit: bool = True,
    ):
        profile = self._profile(operation_id)
        current = self.repository.current_status(profile.id)
        if current not in (BUDGET_DRAFT, BUDGET_REJECTED):
            raise ValidationError(
                ["El presupuesto ya está en revisión o aprobado."]
            )
        if profile.budget is None or profile.budget <= Decimal("0"):
            raise ValidationError(
                ["Define un presupuesto mayor a cero antes de enviarlo."]
            )
        operation = profile.operation
        if operation is None or not operation.items:
            raise ValidationError(
                ["Agrega al menos un producto antes de enviar el presupuesto."]
            )
        return self._transition(
            profile,
            current,
            BUDGET_SUBMITTED,
            actor_id,
            note,
            "BUDGET_SUBMIT",
            commit,
        )

    def approve(
        self,
        operation_id: int,
        actor_id: int | None,
        note: str | None = None,
        commit: bool = True,
    ):
        return self._decide(
            operation_id,
            actor_id,
            note,
            BUDGET_APPROVED,
            "BUDGET_APPROVE",
            commit,
        )

    def reject(
        self,
        operation_id: int,
        actor_id: int | None,
        note: str | None,
        commit: bool = True,
    ):
        if not (note or "").strip():
            raise ValidationError(["Indica el motivo del rechazo."])
        return self._decide(
            operation_id,
            actor_id,
            note,
            BUDGET_REJECTED,
            "BUDGET_REJECT",
            commit,
        )

    def _decide(
        self,
        operation_id: int,
        actor_id: int | None,
        note: str | None,
        new_status: str,
        action: str,
        commit: bool,
    ):
        profile = self._profile(operation_id)
        current = self.repository.current_status(profile.id)
        if current != BUDGET_SUBMITTED:
            raise ValidationError(
                ["Solo se puede decidir un presupuesto en revisión."]
            )
        return self._transition(
            profile,
            current,
            new_status,
            actor_id,
            note,
            action,
            commit,
        )

    def _transition(
        self,
        profile,
        current: str,
        new_status: str,
        actor_id: int | None,
        note: str | None,
        action: str,
        commit: bool,
    ):
        try:
            approval = self.repository.add(
                profile.id,
                current,
                new_status,
                actor_id,
                note,
                commit=False,
            )
            self.audit.log(
                actor_id,
                action,
                "operation_trade_profiles",
                profile.id,
                f"Presupuesto: {current} -> {new_status}",
                commit=False,
            )
            if commit:
                self.repository.commit()
            return approval
        except Exception:
            self.repository.rollback()
            raise
