from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy.orm import Session

from microservices.common import (
    Principal, audit_write, install_error_handlers, internal_headers, require_role, settings,
)
from pydantic import BaseModel

from .database import Base, engine, get_db
from .models import ReportRequest

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Reporting Service", version="1.0.0", lifespan=lifespan)
install_error_handlers(app)


class MostBorrowedItem(BaseModel):
    title: str
    borrow_count: int


class MemberActivityItem(BaseModel):
    membership_no: str
    loan_count: int


class MostBorrowedPage(BaseModel):
    items: list[MostBorrowedItem]
    total: int
    page: int
    size: int


class MemberActivityPage(BaseModel):
    items: list[MemberActivityItem]
    total: int
    page: int
    size: int


def report_data(path: str, params: dict) -> dict:
    try:
        response = httpx.get(
            f"{settings.circulation_service_url}/internal/reports/{path}",
            headers=internal_headers(), params=params, timeout=8,
        )
        response.raise_for_status()
        return response.json()
    except httpx.HTTPError:
        raise HTTPException(503, "Circulation service is unavailable")


def record_request(db: Session, report_name: str, user: Principal) -> None:
    db.add(ReportRequest(report_name=report_name, requested_by=str(user.id)))
    db.commit()
    audit_write(f"report_{report_name}", user.id)


@app.get("/reports/most-borrowed", response_model=MostBorrowedPage)
def most_borrowed(title: str | None = Query(None, max_length=200),
                  page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100),
                  order: str = Query("desc", pattern="^(asc|desc)$"),
                  user: Principal = Depends(require_role("LIBRARIAN")),
                  db: Session = Depends(get_db)) -> dict:
    result = report_data("most-borrowed", {
        "title": title, "page": page, "size": size, "order": order,
    })
    record_request(db, "most-borrowed", user)
    return result


@app.get("/reports/member-activity", response_model=MemberActivityPage)
def member_activity(membership_no: str | None = Query(None, max_length=32),
                    page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100),
                    order: str = Query("desc", pattern="^(asc|desc)$"),
                    user: Principal = Depends(require_role("LIBRARIAN")),
                    db: Session = Depends(get_db)) -> dict:
    result = report_data("member-activity", {
        "membership_no": membership_no, "page": page, "size": size, "order": order,
    })
    record_request(db, "member-activity", user)
    return result


@app.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    from sqlalchemy import text
    db.execute(text("SELECT 1"))
    return {"service": "reporting", "database": "ok"}
