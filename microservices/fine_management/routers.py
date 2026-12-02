from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from microservices.common import Principal, require_internal_key, require_role
from .database import get_db
from .schemas import (
    FineCreate, FinePage, FinePayment, FineResponse, MemberFinePage, OutstandingFine,
)
from . import services

router = APIRouter()


@router.get("/fines/me", response_model=MemberFinePage)
def my_fines(is_paid: bool | None = None, page: int = Query(1, ge=1),
             size: int = Query(10, ge=1, le=100),
             order: str = Query("desc", pattern="^(asc|desc)$"),
             user: Principal = Depends(require_role("MEMBER")),
             db: Session = Depends(get_db)) -> dict:
    return services.my_fines(is_paid, page, size, order, user.id, db)


@router.get("/fines", response_model=FinePage)
def list_fines(is_paid: bool | None = None, page: int = Query(1, ge=1),
               size: int = Query(10, ge=1, le=100),
               order: str = Query("desc", pattern="^(asc|desc)$"),
               user: Principal = Depends(require_role("LIBRARIAN")),
               db: Session = Depends(get_db)) -> dict:
    _ = user
    return services.list_fines(is_paid, page, size, order, db)


@router.post("/fines/{fine_id}/pay", response_model=FineResponse)
def pay_fine(fine_id: UUID, data: FinePayment,
             user: Principal = Depends(require_role("LIBRARIAN", "MEMBER")),
             db: Session = Depends(get_db)) -> dict:
    return services.pay_fine(fine_id, data, user.id, user.role, db)


@router.post("/internal/fines", status_code=201, dependencies=[Depends(require_internal_key)])
def create_fine(data: FineCreate, db: Session = Depends(get_db)) -> dict:
    return services.create_fine(data, db)


@router.get("/internal/fines/outstanding/{member_id}", response_model=OutstandingFine,
            dependencies=[Depends(require_internal_key)])
def outstanding(member_id: UUID, db: Session = Depends(get_db)) -> dict:
    return services.outstanding(member_id, db)


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    return services.health(db)
