from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

import httpx
from fastapi import HTTPException
from sqlalchemy import func, text, update
from sqlalchemy.orm import Session

from microservices.common import audit_write, internal_headers, settings
from .models import Fine
from .schemas import FineCreate, FinePayment


def fine_output(fine: Fine) -> dict:
    return {"id": str(fine.id), "loan_id": str(fine.loan_id), "member_id": str(fine.member_id),
            "amount": str(fine.amount), "reason": fine.reason,
            "is_paid": fine.is_paid, "paid_on": fine.paid_on}


def member_id_for_user(user_id: UUID) -> UUID:
    try:
        response = httpx.get(
            f"{settings.auth_service_url}/internal/members/by-user/{user_id}",
            headers=internal_headers(), timeout=5,
        )
        response.raise_for_status()
        return UUID(response.json()["id"])
    except httpx.HTTPError:
        raise HTTPException(503, "Membership service is unavailable")


def my_fines(is_paid: bool | None, page: int, size: int, order: str,
             user_id: UUID, db: Session) -> dict:
    member_id = member_id_for_user(user_id)
    query = db.query(Fine).filter(Fine.member_id == member_id)
    if is_paid is not None:
        query = query.filter(Fine.is_paid.is_(is_paid))
    query = query.order_by(Fine.created_at.desc() if order == "desc" else Fine.created_at.asc())
    total = query.count()
    rows = query.offset((page - 1) * size).limit(size).all()
    outstanding_amount = db.query(func.coalesce(func.sum(Fine.amount), 0)).filter(
        Fine.member_id == member_id, Fine.is_paid.is_(False)
    ).scalar()
    return {"items": [fine_output(row) for row in rows], "total": total, "page": page,
            "size": size, "total_outstanding": str(outstanding_amount)}


def list_fines(is_paid: bool | None, page: int, size: int, order: str,
               db: Session) -> dict:
    query = db.query(Fine)
    if is_paid is not None:
        query = query.filter(Fine.is_paid.is_(is_paid))
    query = query.order_by(Fine.created_at.desc() if order == "desc" else Fine.created_at.asc())
    total = query.count()
    rows = query.offset((page - 1) * size).limit(size).all()
    return {"items": [fine_output(row) for row in rows],
            "total": total, "page": page, "size": size}


def pay_fine(fine_id: UUID, data: FinePayment, user_id: UUID, user_role: str,
             db: Session) -> dict:
    fine = db.get(Fine, fine_id)
    if not fine:
        raise HTTPException(404, "Fine not found")
    if user_role == "MEMBER" and fine.member_id != member_id_for_user(user_id):
        raise HTTPException(403, "You can only pay your own fines")
    if fine.is_paid:
        raise HTTPException(409, "This fine has already been paid")
    if data.amount.quantize(Decimal("0.01")) != fine.amount:
        raise HTTPException(400, "Payment must match the outstanding fine amount")
    paid_on = datetime.now(timezone.utc)
    changed = db.execute(
        update(Fine).where(Fine.id == fine_id, Fine.is_paid.is_(False))
        .values(is_paid=True, paid_on=paid_on)
    )
    if not changed.rowcount:
        db.rollback()
        raise HTTPException(409, "This fine has already been paid")
    db.commit()
    db.refresh(fine)
    audit_write("fine_paid", user_id)
    return fine_output(fine)


def create_fine(data: FineCreate, db: Session) -> dict:
    loan_id = UUID(data.loan_id)
    existing = db.query(Fine).filter(Fine.loan_id == loan_id).first()
    if existing:
        return fine_output(existing)
    fine = Fine(loan_id=loan_id, member_id=UUID(data.member_id),
                amount=data.amount, reason=data.reason)
    db.add(fine)
    db.commit()
    db.refresh(fine)
    return fine_output(fine)


def outstanding(member_id: UUID, db: Session) -> dict:
    amount = db.query(func.coalesce(func.sum(Fine.amount), 0)).filter(
        Fine.member_id == member_id, Fine.is_paid.is_(False)
    ).scalar()
    return {"member_id": str(member_id), "amount": str(amount)}


def health(db: Session) -> dict:
    db.execute(text("SELECT 1"))
    return {"service": "fine-management", "database": "ok"}
