"""Pantallas informativas y servicios de primera etapa del portal."""
from __future__ import annotations
from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session, joinedload, selectinload
from app.core.import_estimator import calculate_import_costs
from app.content.glossary import GLOSSARY
from app.database import get_db
from app.flash import flash
from app.models import AuditLog, SupportMessage, SupportTicket, User
from app.security import require_admin, require_login
from app.templating import templates

router = APIRouter(tags=["international-trade-portal"])


def _my_tickets(db: Session, user_id: int):
    return (
        db.query(SupportTicket)
        .options(selectinload(SupportTicket.replies))
        .filter(SupportTicket.user_id == user_id)
        .order_by(SupportTicket.id.desc())
        .limit(10)
        .all()
    )


def _ticket_or_404(db: Session, ticket_id: int) -> SupportTicket:
    ticket = db.get(SupportTicket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada.")
    return ticket


DEFAULT_COSTS = {
    "budget": "10000", "quantity": "1000", "unit_price": "5",
    "origin_charges":"0", "freight":"1000", "insurance_pct":"1",
    "insurance_amount":"", "duty_pct":"10", "fodinfa_pct":"0.5",
    "vat_pct":"15", "ice":"0", "isd":"0", "destination_charges":"200",
    "broker":"150", "delivery":"100", "other":"50",
}

@router.get("/herramientas/calculadora")
def calculator_page(request: Request, user: User = Depends(require_login)):
    return templates.TemplateResponse(request, "portal/calculator.html", {
        "user": user, "values": DEFAULT_COSTS, "result": calculate_import_costs(DEFAULT_COSTS), "is_example": True,
    })

@router.post("/herramientas/calculadora")
async def calculator_result(request: Request, user: User = Depends(require_login)):
    form = await request.form()
    values = {key: str(form.get(key, '' if key == 'insurance_amount' else '0')) for key in DEFAULT_COSTS}
    try:
        result = calculate_import_costs(values)
        error = None
    except ValueError as exc:
        result = None
        error = str(exc)
    return templates.TemplateResponse(request, "portal/calculator.html", {
        "user": user, "values": values, "result": result, "error": error, "is_example":False,
    }, status_code=400 if error else 200)

@router.get("/informacion")
def information(request: Request, user: User = Depends(require_login)):
    return templates.TemplateResponse(request, "portal/information.html", {"user": user, "glossary": GLOSSARY})

@router.get("/ayuda")
def help_page(request: Request, user: User = Depends(require_login), db: Session = Depends(get_db)):
    tickets = _my_tickets(db, user.id)
    return templates.TemplateResponse(request, "portal/help.html", {"user": user, "tickets": tickets, "values": {}})

@router.post("/ayuda")
def help_submit(
    request: Request, subject: str = Form(...), message: str = Form(...),
    user: User = Depends(require_login), db: Session = Depends(get_db),
):
    subject, message = subject.strip(), message.strip()
    errors = []
    if not 4 <= len(subject) <= 120:
        errors.append("El asunto debe contener entre 4 y 120 caracteres.")
    if not 10 <= len(message) <= 3000:
        errors.append("El mensaje debe contener entre 10 y 3.000 caracteres.")
    if errors:
        tickets = _my_tickets(db, user.id)
        return templates.TemplateResponse(request, "portal/help.html", {
            "user": user, "tickets": tickets, "errors": errors,
            "values": {"subject": subject, "message": message},
        }, status_code=status.HTTP_400_BAD_REQUEST)
    db.add(SupportTicket(user_id=user.id, subject=subject, message=message))
    db.commit()
    flash(request, "Solicitud registrada. Se guardó en el centro de soporte del portal.", "success")
    return RedirectResponse("/ayuda", status_code=status.HTTP_303_SEE_OTHER)

@router.get("/admin/soporte")
def support_inbox(request: Request, user: User = Depends(require_admin), db: Session = Depends(get_db)):
    tickets = db.query(SupportTicket).options(joinedload(SupportTicket.user), selectinload(SupportTicket.replies)).order_by(SupportTicket.id.desc()).limit(200).all()
    return templates.TemplateResponse(request, "portal/support_admin.html", {"user": user, "tickets": tickets})


@router.post("/admin/soporte/{ticket_id}/close")
def close_ticket(
    request: Request, ticket_id: int,
    user: User = Depends(require_admin), db: Session = Depends(get_db),
):
    ticket = db.get(SupportTicket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada.")
    if ticket.status != "CLOSED":
        ticket.status = "CLOSED"
        db.add(AuditLog(user_id=user.id, action="CLOSE", entity="support_tickets", entity_id=ticket.id, detail=f"Solicitud #{ticket.id} cerrada"))
        db.commit()
        flash(request, f"Solicitud #{ticket.id} marcada como resuelta.", "success")
    else:
        flash(request, f"La solicitud #{ticket.id} ya estaba resuelta.", "info")
    return RedirectResponse("/admin/soporte", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/admin/soporte/{ticket_id}/reopen")
def reopen_ticket(
    request: Request, ticket_id: int,
    user: User = Depends(require_admin), db: Session = Depends(get_db),
):
    ticket = db.get(SupportTicket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada.")
    if ticket.status != "OPEN":
        ticket.status = "OPEN"
        db.add(AuditLog(user_id=user.id, action="REOPEN", entity="support_tickets", entity_id=ticket.id, detail=f"Solicitud #{ticket.id} reabierta"))
        db.commit()
        flash(request, f"Solicitud #{ticket.id} reabierta.", "success")
    else:
        flash(request, f"La solicitud #{ticket.id} ya estaba abierta.", "info")
    return RedirectResponse("/admin/soporte", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/admin/soporte/{ticket_id}/reply")
def admin_reply_ticket(
    request: Request,
    ticket_id: int,
    message: str = Form(...),
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """El administrador responde a una consulta abierta del usuario."""
    ticket = _ticket_or_404(db, ticket_id)
    text = message.strip()
    if ticket.status != "OPEN":
        flash(request, "Reabra primero la solicitud para responder.", "error")
    elif not 2 <= len(text) <= 3000:
        flash(request, "La respuesta debe tener entre 2 y 3.000 caracteres.", "error")
    else:
        db.add(SupportMessage(ticket_id=ticket.id, author_id=user.id, is_admin=True, body=text))
        db.add(AuditLog(user_id=user.id, action="REPLY", entity="support_tickets", entity_id=ticket.id, detail=f"Respuesta administrativa a solicitud #{ticket.id}"))
        db.commit()
        flash(request, f"Respuesta enviada a la cuenta del usuario (solicitud #{ticket.id}).", "success")
    return RedirectResponse("/admin/soporte", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/ayuda/{ticket_id}/reply")
def user_reply_ticket(
    request: Request,
    ticket_id: int,
    message: str = Form(...),
    user: User = Depends(require_login),
    db: Session = Depends(get_db),
):
    """Solo el dueño del ticket puede responder dentro de su conversación."""
    ticket = _ticket_or_404(db, ticket_id)
    if ticket.user_id != user.id:
        raise HTTPException(status_code=403, detail="No tiene acceso a esta solicitud.")
    text = message.strip()
    if ticket.status != "OPEN":
        flash(request, "Esta solicitud está cerrada. Reábrala para escribir.", "error")
    elif not 2 <= len(text) <= 3000:
        flash(request, "El mensaje debe tener entre 2 y 3.000 caracteres.", "error")
    else:
        db.add(SupportMessage(ticket_id=ticket.id, author_id=user.id, is_admin=False, body=text))
        db.commit()
        flash(request, "Tu mensaje se guardó en la conversación.", "success")
    return RedirectResponse("/ayuda", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/ayuda/{ticket_id}/reopen")
def user_reopen_ticket(
    request: Request,
    ticket_id: int,
    user: User = Depends(require_login),
    db: Session = Depends(get_db),
):
    ticket = _ticket_or_404(db, ticket_id)
    if ticket.user_id != user.id:
        raise HTTPException(status_code=403, detail="No tiene acceso a esta solicitud.")
    if ticket.status == "CLOSED":
        ticket.status = "OPEN"
        db.commit()
        flash(request, "Solicitud reabierta. Puedes escribir nuevamente.", "success")
    return RedirectResponse("/ayuda", status_code=status.HTTP_303_SEE_OTHER)
