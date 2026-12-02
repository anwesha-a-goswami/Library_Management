from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from microservices.common import Principal, require_role
from .database import get_db
from .schemas import MemberActivityPage, MostBorrowedPage
from . import services

router = APIRouter()


@router.get("/reports/most-borrowed", response_model=MostBorrowedPage)
def most_borrowed(title: str | None = Query(None, max_length=200),
                  page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100),
                  order: str = Query("desc", pattern="^(asc|desc)$"),
                  user: Principal = Depends(require_role("LIBRARIAN")),
                  db: Session = Depends(get_db)) -> dict:
    return services.most_borrowed(title, page, size, order, user.id, db)


@router.get("/reports/member-activity", response_model=MemberActivityPage)
def member_activity(membership_no: str | None = Query(None, max_length=32),
                    page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100),
                    order: str = Query("desc", pattern="^(asc|desc)$"),
                    user: Principal = Depends(require_role("LIBRARIAN")),
                    db: Session = Depends(get_db)) -> dict:
    return services.member_activity(membership_no, page, size, order, user.id, db)


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    return services.health(db)
