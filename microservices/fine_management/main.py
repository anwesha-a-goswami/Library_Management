from datetime import datetime, timezone
from decimal import Decimal
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, Response
from sqlalchemy import func
from sqlalchemy import update
from sqlalchemy.orm import Session

from microservices.common import (
    Principal, audit_write, install_error_handlers, internal_headers,
    require_internal_key, require_role, settings,
)
from .database import Base, engine, get_db
from .models import Fine
from .schemas import (
    FineCreate, FinePage, FinePayment, FineResponse, MemberFinePage, OutstandingFine,
)

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Fine Management Service", version="1.0.0", lifespan=lifespan)
install_error_handlers(app)


def fine_output(fine: Fine) -> dict:
    return {"id": str(fine.id), "loan_id": str(fine.loan_id), "member_id": str(fine.member_id),
            "amount": str(fine.amount), "reason": fine.reason,
            "is_paid": fine.is_paid, "paid_on": fine.paid_on}


def member_id_for_user(user: Principal) -> UUID:
    try:
        response = httpx.get(
            f"{settings.auth_service_url}/internal/members/by-user/{user.id}",
            headers=internal_headers(), timeout=5,
        )
        response.raise_for_status()
        return UUID(response.json()["id"])
    except httpx.HTTPError:
        raise HTTPException(503, "Membership service is unavailable")


@app.get("/fines/me", response_model=MemberFinePage)
def my_fines(is_paid: bool | None = None, page: int = Query(1, ge=1),
             size: int = Query(10, ge=1, le=100),
             order: str = Query("desc", pattern="^(asc|desc)$"),
             user: Principal = Depends(require_role("MEMBER")),
             db: Session = Depends(get_db)) -> dict:
    member_id = member_id_for_user(user)
    query = db.query(Fine).filter(Fine.member_id == member_id)
    if is_paid is not None:
        query = query.filter(Fine.is_paid.is_(is_paid))
    query = query.order_by(Fine.created_at.desc() if order == "desc" else Fine.created_at.asc())
    total = query.count()
    rows = query.offset((page - 1) * size).limit(size).all()
    outstanding = db.query(func.coalesce(func.sum(Fine.amount), 0)).filter(
        Fine.member_id == member_id, Fine.is_paid.is_(False)
    ).scalar()
    return {"items": [fine_output(row) for row in rows], "total": total, "page": page,
            "size": size, "total_outstanding": str(outstanding)}


@app.get("/fines", response_model=FinePage)
def list_fines(is_paid: bool | None = None, page: int = Query(1, ge=1),
               size: int = Query(10, ge=1, le=100),
               order: str = Query("desc", pattern="^(asc|desc)$"),
               user: Principal = Depends(require_role("LIBRARIAN")),
               db: Session = Depends(get_db)) -> dict:
    query = db.query(Fine)
    if is_paid is not None:
        query = query.filter(Fine.is_paid.is_(is_paid))
    query = query.order_by(Fine.created_at.desc() if order == "desc" else Fine.created_at.asc())
    total = query.count()
    rows = query.offset((page - 1) * size).limit(size).all()
    return {"items": [fine_output(row) for row in rows], "total": total, "page": page, "size": size}


@app.post("/fines/{fine_id}/pay", response_model=FineResponse)
def pay_fine(fine_id: UUID, data: FinePayment,
             user: Principal = Depends(require_role("LIBRARIAN", "MEMBER")),
             db: Session = Depends(get_db)) -> dict:
    fine = db.get(Fine, fine_id)
    if not fine:
        raise HTTPException(404, "Fine not found")
    if user.role == "MEMBER" and fine.member_id != member_id_for_user(user):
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
    audit_write("fine_paid", user.id)
    return fine_output(fine)


@app.post("/internal/fines", status_code=201, dependencies=[Depends(require_internal_key)])
def create_fine(data: FineCreate, db: Session = Depends(get_db)) -> dict:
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


@app.get("/internal/fines/outstanding/{member_id}", response_model=OutstandingFine,
         dependencies=[Depends(require_internal_key)])
def outstanding(member_id: UUID, db: Session = Depends(get_db)) -> dict:
    amount = db.query(func.coalesce(func.sum(Fine.amount), 0)).filter(
        Fine.member_id == member_id, Fine.is_paid.is_(False)
    ).scalar()
    return {"member_id": str(member_id), "amount": str(amount)}


@app.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    from sqlalchemy import text
    db.execute(text("SELECT 1"))
    return {"service": "fine-management", "database": "ok"}
