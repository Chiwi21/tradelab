"""Panel exclusivo del administrador: demanda potencial según presupuestos."""
from __future__ import annotations
from fastapi import APIRouter, Depends, Request, Query
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import User
from app.security import require_admin
from app.services.budget_analytics import budget_overview
from app.templating import templates

router = APIRouter(tags=['budget-analytics'])

@router.get('/admin/costos')
def admin_budgets(request: Request, months: int = Query(12, ge=3, le=24),
                  user: User = Depends(require_admin), db: Session = Depends(get_db)):
    return templates.TemplateResponse(request, 'admin/budgets.html',
        {'user': user, 'insights': budget_overview(db, months=months), 'months': months})
