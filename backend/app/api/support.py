from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models as m, schemas as s, services as svc
from app.core.dependencies import allow, current_user
from app.db.session import get_db

router = APIRouter(prefix="/api/v1/support", tags=["support"])


@router.get("/faqs", response_model=list[s.SupportFAQ])
def list_faqs(_user: m.User = Depends(current_user)):
    return [{"question": item["question"], "answer": item["answer"]} for item in svc.SUPPORT_ANSWERS]


@router.post("/chat", response_model=s.SupportChatResponse)
def chat(data: s.SupportChatRequest, _user: m.User = Depends(current_user)):
    return svc.answer_support_question(data.message)


@router.get("/tickets", response_model=list[s.SupportTicketOut])
def list_tickets(db: Session = Depends(get_db), user: m.User = Depends(current_user)):
    query = select(m.SupportTicket).where(m.SupportTicket.organization_id == user.organization_id)
    if user.role != m.Role.OWNER:
        query = query.where(m.SupportTicket.created_by == user.id)
    return db.scalars(query.order_by(m.SupportTicket.created_at.desc())).all()


@router.post("/tickets", response_model=s.SupportTicketOut, status_code=201)
def create_ticket(data: s.SupportTicketCreate, db: Session = Depends(get_db), user: m.User = Depends(current_user)):
    ticket = m.SupportTicket(organization_id=user.organization_id, created_by=user.id, **data.model_dump())
    db.add(ticket)
    db.flush()
    svc.audit(db, user, "support_ticket.create", ticket)
    db.commit()
    return ticket


@router.patch("/tickets/{ticket_id}", response_model=s.SupportTicketOut)
def update_ticket(ticket_id: UUID, data: s.SupportTicketUpdate, db: Session = Depends(get_db), user: m.User = Depends(allow(m.Role.OWNER))):
    ticket = db.scalar(select(m.SupportTicket).where(
        m.SupportTicket.id == ticket_id,
        m.SupportTicket.organization_id == user.organization_id,
    ).with_for_update())
    if not ticket:
        raise HTTPException(404, "Support ticket not found")
    ticket.status = data.status
    svc.audit(db, user, "support_ticket.update", ticket, {"status": data.status})
    db.commit()
    return ticket
