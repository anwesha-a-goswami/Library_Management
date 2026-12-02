from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

import httpx
from fastapi import HTTPException
from sqlalchemy import func, text, update
from sqlalchemy.orm import Session

from microservices.common import (
    audit_write, internal_headers, settings,
)
from .models import Loan, LoanStatus
from .rules import calculate_fine
from .schemas import IssueRequest


def service_get(url: str) -> dict:
    try:
        response = httpx.get(url, headers=internal_headers(), timeout=5)
        if response.status_code >= 400:
            raise HTTPException(response.status_code, response.json().get("detail", "Service request failed"))
        return response.json()
    except httpx.HTTPError:
        raise HTTPException(503, "A required library service is unavailable")


def service_post(url: str, data: dict) -> dict:
    try:
        response = httpx.post(url, json=data, headers=internal_headers(), timeout=5)
        if response.status_code >= 400:
            raise HTTPException(response.status_code, response.json().get("detail", "Service request failed"))
        return response.json()
    except httpx.HTTPError:
        raise HTTPException(503, "A required library service is unavailable")


def service_patch(url: str, data: dict) -> dict:
    try:
        response = httpx.patch(url, json=data, headers=internal_headers(), timeout=5)
        if response.status_code >= 400:
            raise HTTPException(response.status_code, response.json().get("detail", "Service request failed"))
        return response.json()
    except httpx.HTTPError:
        raise HTTPException(503, "A required library service is unavailable")


def member_details(member_id: UUID) -> dict:
    return service_get(f"{settings.auth_service_url}/internal/members/{member_id}")


def member_for_user(user_id: UUID) -> dict:
    return service_get(f"{settings.auth_service_url}/internal/members/by-user/{user_id}")


def loan_output(loan: Loan) -> dict:
    return {"id": str(loan.id), "member_id": str(loan.member_id),
            "copy_id": str(loan.copy_id), "book_title": loan.book_title,
            "membership_no": loan.membership_no,
            "barcode": loan.barcode, "issued_on": loan.issued_on,
            "due_on": loan.due_on, "returned_on": loan.returned_on,
            "renewed_count": loan.renewed_count, "status": loan.status.value}


def issue(data: IssueRequest, user_id: UUID, db: Session) -> dict:
    member = member_details(data.member_id)
    if member["status"] != "ACTIVE" or not member["is_active"]:
        raise HTTPException(403, "This membership is not active")
    copy = service_get(f"{settings.catalogue_service_url}/internal/copies/{data.copy_id}")
    if copy["book_is_deleted"]:
        raise HTTPException(404, "This book is no longer in the catalogue")
    if copy["status"] != "AVAILABLE":
        raise HTTPException(409, "This copy is not available")
    active_count = db.query(Loan).filter(
        Loan.member_id == data.member_id, Loan.status == LoanStatus.ACTIVE
    ).count()
    if active_count >= member["borrow_limit"]:
        raise HTTPException(409, "Borrowing limit reached")
    unpaid = service_get(
        f"{settings.fine_service_url}/internal/fines/outstanding/{data.member_id}"
    )
    if Decimal(unpaid["amount"]) >= settings.unpaid_fine_limit:
        raise HTTPException(403, "Outstanding fines exceed the borrowing threshold")

    now = datetime.now(timezone.utc)
    loan = Loan(
        copy_id=data.copy_id, book_id=UUID(copy["book_id"]), member_id=data.member_id,
        membership_no=member["membership_no"], book_title=copy["book_title"],
        barcode=copy["barcode"], issued_on=now,
        due_on=now + timedelta(days=settings.default_loan_days),
    )
    service_patch(
        f"{settings.catalogue_service_url}/internal/copies/{data.copy_id}/status",
        {"status": "ISSUED"},
    )
    db.add(loan)
    try:
        db.commit()
        db.refresh(loan)
    except Exception:
        db.rollback()
        service_patch(
            f"{settings.catalogue_service_url}/internal/copies/{data.copy_id}/status",
            {"status": "AVAILABLE"},
        )
        raise
    audit_write("loan_issued", user_id)
    return loan_output(loan)


def return_loan(loan_id: UUID, user_id: UUID, db: Session) -> dict:
    loan = db.get(Loan, loan_id)
    if not loan:
        raise HTTPException(404, "Loan not found")
    if loan.status != LoanStatus.ACTIVE:
        raise HTTPException(409, "This loan has already been returned")
    now = datetime.now(timezone.utc)
    late_days, amount = calculate_fine(loan.due_on, now, settings.fine_per_day)
    fine = None
    if late_days:
        fine = service_post(f"{settings.fine_service_url}/internal/fines", {
            "loan_id": str(loan.id), "member_id": str(loan.member_id),
            "amount": str(amount), "reason": f"Returned {late_days} day(s) late",
        })
    service_patch(
        f"{settings.catalogue_service_url}/internal/copies/{loan.copy_id}/status",
        {"status": "AVAILABLE"},
    )
    result = db.execute(
        update(Loan).where(
            Loan.id == loan_id, Loan.status == LoanStatus.ACTIVE,
        ).values(returned_on=now, status=LoanStatus.RETURNED)
    )
    if not result.rowcount:
        db.rollback()
        raise HTTPException(409, "This loan has already been returned")
    db.commit()
    db.refresh(loan)
    audit_write("loan_returned", user_id)
    return {"loan_id": str(loan.id), "status": loan.status.value, "fine": fine}


def renew(loan_id: UUID, user_id: UUID, db: Session) -> dict:
    loan = db.get(Loan, loan_id)
    if not loan:
        raise HTTPException(404, "Loan not found")
    member = member_for_user(user_id)
    if loan.member_id != UUID(member["id"]):
        raise HTTPException(403, "You can only renew your own loan")
    if loan.status != LoanStatus.ACTIVE:
        raise HTTPException(409, "Only active loans can be renewed")
    now = datetime.now(timezone.utc)
    due_on = loan.due_on if loan.due_on.tzinfo else loan.due_on.replace(tzinfo=timezone.utc)
    if due_on < now:
        raise HTTPException(409, "An overdue loan cannot be renewed")
    if loan.renewed_count >= 1:
        raise HTTPException(409, "This loan has already been renewed")
    if member["status"] != "ACTIVE" or not member["is_active"]:
        raise HTTPException(403, "Inactive members cannot renew loans")
    result = db.execute(
        update(Loan).where(
            Loan.id == loan_id,
            Loan.status == LoanStatus.ACTIVE,
            Loan.renewed_count == 0,
            Loan.due_on >= now,
        ).values(
            due_on=due_on + timedelta(days=settings.renewal_days),
            renewed_count=Loan.renewed_count + 1,
        ).execution_options(synchronize_session=False)
    )
    if not result.rowcount:
        db.rollback()
        raise HTTPException(409, "This loan is no longer eligible for renewal")
    db.commit()
    db.refresh(loan)
    audit_write("loan_renewed", user_id)
    return {"id": str(loan.id), "due_on": loan.due_on, "renewed_count": loan.renewed_count}


def my_loans(status: str | None, page: int, size: int, order: str,
             user_id: UUID, db: Session) -> dict:
    member = member_for_user(user_id)
    query = db.query(Loan).filter(Loan.member_id == UUID(member["id"]))
    if status:
        try:
            query = query.filter(Loan.status == LoanStatus(status.upper()))
        except ValueError:
            raise HTTPException(422, "Invalid loan status")
    query = query.order_by(Loan.issued_on.desc() if order == "desc" else Loan.issued_on.asc())
    total = query.count()
    rows = query.offset((page - 1) * size).limit(size).all()
    return {"items": [loan_output(row) for row in rows], "total": total, "page": page, "size": size}


def overdue(page: int, size: int, order: str, member_id: UUID | None, db: Session) -> dict:
    now = datetime.now(timezone.utc)
    query = db.query(Loan).filter(
        Loan.status == LoanStatus.ACTIVE, Loan.due_on < now
    )
    if member_id:
        query = query.filter(Loan.member_id == member_id)
    query = query.order_by(Loan.due_on.desc() if order == "desc" else Loan.due_on.asc())
    total = query.count()
    rows = query.offset((page - 1) * size).limit(size).all()
    return {"items": [{
        "loan_id": str(row.id), "member_id": str(row.member_id),
        "membership_no": row.membership_no, "book": row.book_title,
        "due_on": row.due_on,
    } for row in rows], "total": total, "page": page, "size": size}


def report_most_borrowed(title: str | None, page: int, size: int,
                         order: str, db: Session) -> dict:
    query = db.query(
        Loan.book_id, Loan.book_title, func.count(Loan.id).label("borrow_count")
    ).group_by(Loan.book_id, Loan.book_title)
    if title:
        query = query.filter(Loan.book_title.ilike(f"%{title}%"))
    total = query.count()
    sort_column = func.count(Loan.id)
    query = query.order_by(sort_column.desc() if order == "desc" else sort_column.asc())
    rows = query.offset((page - 1) * size).limit(size).all()
    return {"items": [{"title": row.book_title, "borrow_count": row.borrow_count}
                      for row in rows], "total": total, "page": page, "size": size}


def report_member_activity(membership_no: str | None, page: int, size: int,
                           order: str, db: Session) -> dict:
    query = db.query(
        Loan.membership_no, func.count(Loan.id).label("loan_count")
    ).group_by(Loan.membership_no)
    if membership_no:
        query = query.filter(Loan.membership_no == membership_no)
    total = query.count()
    sort_column = func.count(Loan.id)
    query = query.order_by(sort_column.desc() if order == "desc" else sort_column.asc())
    rows = query.offset((page - 1) * size).limit(size).all()
    return {"items": [{"membership_no": row.membership_no, "loan_count": row.loan_count}
                      for row in rows], "total": total, "page": page, "size": size}


def health(db: Session) -> dict:
    db.execute(text("SELECT 1"))
    return {"service": "circulation", "database": "ok"}
