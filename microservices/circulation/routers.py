from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from microservices.common import Principal, require_internal_key, require_role
from .database import get_db
from .schemas import (
    IssueRequest, LoanPage, LoanResponse, MemberActivityReportPage,
    MostBorrowedReportPage, OverduePage, RenewResponse, ReturnResponse,
)
from . import services

router = APIRouter()


@router.post("/loans/issue", status_code=201, response_model=LoanResponse)
def issue(data: IssueRequest, user: Principal = Depends(require_role("LIBRARIAN")),
          db: Session = Depends(get_db)) -> dict:
    return services.issue(data, user.id, db)


@router.post("/loans/{loan_id}/return", response_model=ReturnResponse)
def return_loan(loan_id: UUID, user: Principal = Depends(require_role("LIBRARIAN")),
                db: Session = Depends(get_db)) -> dict:
    return services.return_loan(loan_id, user.id, db)


@router.post("/loans/{loan_id}/renew", response_model=RenewResponse)
def renew(loan_id: UUID, user: Principal = Depends(require_role("MEMBER")),
          db: Session = Depends(get_db)) -> dict:
    return services.renew(loan_id, user.id, db)


@router.get("/loans/me", response_model=LoanPage)
def my_loans(status: str | None = Query(None, max_length=20),
             page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100),
             order: str = Query("desc", pattern="^(asc|desc)$"),
             user: Principal = Depends(require_role("MEMBER")),
             db: Session = Depends(get_db)) -> dict:
    return services.my_loans(status, page, size, order, user.id, db)


@router.get("/loans/overdue", response_model=OverduePage)
def overdue(page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100),
            order: str = Query("asc", pattern="^(asc|desc)$"),
            member_id: UUID | None = None,
            user: Principal = Depends(require_role("LIBRARIAN")),
            db: Session = Depends(get_db)) -> dict:
    return services.overdue(page, size, order, member_id, db)


@router.get("/internal/reports/most-borrowed", response_model=MostBorrowedReportPage,
            dependencies=[Depends(require_internal_key)])
def report_most_borrowed(title: str | None = Query(None, max_length=200),
                         page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100),
                         order: str = Query("desc", pattern="^(asc|desc)$"),
                         db: Session = Depends(get_db)) -> dict:
    return services.report_most_borrowed(title, page, size, order, db)


@router.get("/internal/reports/member-activity", response_model=MemberActivityReportPage,
            dependencies=[Depends(require_internal_key)])
def report_member_activity(membership_no: str | None = Query(None, max_length=32),
                           page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100),
                           order: str = Query("desc", pattern="^(asc|desc)$"),
                           db: Session = Depends(get_db)) -> dict:
    return services.report_member_activity(membership_no, page, size, order, db)


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    return services.health(db)
