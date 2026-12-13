"""Extensiones aditivas del Core: no requieren alterar las tablas heredadas."""
from __future__ import annotations
from datetime import datetime
from decimal import Decimal
from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.constants import BUDGET_DRAFT
from app.database import Base

# MODELO PLANIFICACION
class OperationTradeProfile(Base):
    __tablename__ = 'operation_trade_profiles'
    id: Mapped[int] = mapped_column(primary_key=True)
    operation_id: Mapped[int] = mapped_column(ForeignKey('operations.id', ondelete='CASCADE'), unique=True, index=True)
    category: Mapped[str] = mapped_column(String(30), default='general')
    product_name: Mapped[str] = mapped_column(String(160), default='')
    product_description: Mapped[str] = mapped_column(Text, default='')
    hs_code: Mapped[str] = mapped_column(String(20), default='')
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14,2), default=0)
    # - presupuesto declarado
    budget: Mapped[Decimal] = mapped_column(Numeric(14,2), default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    operation = relationship('Operation', back_populates='trade_profile')
    budget_approvals: Mapped[list["BudgetApproval"]] = relationship(
        back_populates="profile",
        cascade="all, delete-orphan",
        order_by="BudgetApproval.id",
    )

    @property
    def budget_status(self) -> str:
        if not self.budget_approvals:
            return BUDGET_DRAFT
        return self.budget_approvals[-1].to_status


class BudgetApproval(Base):
    __tablename__ = "budget_approvals"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("operation_trade_profiles.id", ondelete="CASCADE"), index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    to_status: Mapped[str] = mapped_column(String(20))
    actor_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    profile: Mapped["OperationTradeProfile"] = relationship(
        back_populates="budget_approvals"
    )


class FreightComparison(Base):
    __tablename__ = 'freight_comparisons'
    id: Mapped[int] = mapped_column(primary_key=True)
    operation_id: Mapped[int] = mapped_column(ForeignKey('operations.id', ondelete='CASCADE'), index=True)
    name: Mapped[str] = mapped_column(String(100))
    mode: Mapped[str] = mapped_column(String(10))
    # - datos del comparador
    inputs_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    operation = relationship('Operation')


# --
