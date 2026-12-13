from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants import BUDGET_DRAFT
from app.models import BudgetApproval, OperationTradeProfile


class SqlAlchemyBudgetRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_profile_by_operation(
        self, operation_id: int
    ) -> OperationTradeProfile | None:
        return self.db.scalars(
            select(OperationTradeProfile).where(
                OperationTradeProfile.operation_id == operation_id
            )
        ).first()

    def current_status(self, profile_id: int) -> str:
        approval = self.db.scalars(
            select(BudgetApproval)
            .where(BudgetApproval.profile_id == profile_id)
            .order_by(BudgetApproval.id.desc())
        ).first()
        return approval.to_status if approval else BUDGET_DRAFT

    def history(self, profile_id: int):
        return self.db.scalars(
            select(BudgetApproval)
            .where(BudgetApproval.profile_id == profile_id)
            .order_by(BudgetApproval.id.asc())
        ).all()

    def add(
        self,
        profile_id: int,
        from_status: str | None,
        to_status: str,
        actor_id: int | None,
        note: str | None,
        commit: bool = True,
    ) -> BudgetApproval:
        approval = BudgetApproval(
            profile_id=profile_id,
            from_status=from_status,
            to_status=to_status,
            actor_id=actor_id,
            note=note,
        )
        self.db.add(approval)
        if commit:
            self.db.commit()
            self.db.refresh(approval)
        else:
            self.db.flush()
        return approval

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()
