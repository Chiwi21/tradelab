"""Panel de actividad de usuarios, sin incidencias ni alertas documentales."""
from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse

from app.dependencies import get_audit_service
from app.models import User
from app.repositories.protocols import AuditFilters
from app.security import require_admin
from app.services.audit_service import AuditService
from app.templating import templates

router = APIRouter(tags=["actividad"])


@router.get("/admin/actividad")
def user_activity(
    request: Request,
    q: str = "",
    action: str = "",
    user: User = Depends(require_admin),
    audit: AuditService = Depends(get_audit_service),
):
    return templates.TemplateResponse(
        request,
        "activity/list.html",
        {"user": user, "activity": audit.list(AuditFilters(q=q, action=action)),
         "q": q, "action": action},
    )


@router.get("/alerts", include_in_schema=False)
def previous_activity_page(user: User = Depends(require_admin)):
    """Redirige enlaces anteriores al panel de actividad, sin reactivar alertas."""
    return RedirectResponse("/admin/actividad", status_code=303)
