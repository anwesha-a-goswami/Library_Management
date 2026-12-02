from uuid import UUID

import httpx
from fastapi import HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from microservices.common import audit_write, internal_headers, settings
from .models import ReportRequest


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


def record_request(db: Session, report_name: str, user_id: UUID) -> None:
    db.add(ReportRequest(report_name=report_name, requested_by=str(user_id)))
    db.commit()
    audit_write(f"report_{report_name}", user_id)


def most_borrowed(title: str | None, page: int, size: int, order: str,
                  user_id: UUID, db: Session) -> dict:
    result = report_data("most-borrowed", {
        "title": title, "page": page, "size": size, "order": order,
    })
    record_request(db, "most-borrowed", user_id)
    return result


def member_activity(membership_no: str | None, page: int, size: int, order: str,
                    user_id: UUID, db: Session) -> dict:
    result = report_data("member-activity", {
        "membership_no": membership_no, "page": page, "size": size, "order": order,
    })
    record_request(db, "member-activity", user_id)
    return result


def health(db: Session) -> dict:
    db.execute(text("SELECT 1"))
    return {"service": "reporting", "database": "ok"}
