from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from sqlalchemy.orm import sessionmaker


def test_circulation_issue_renew_ownership_and_return(
    circulation_client, access_token, monkeypatch,
):
    from microservices.circulation import services as circulation
    from microservices.circulation.database import engine
    from microservices.circulation.models import Loan

    member_id = uuid4()
    copy_id = uuid4()
    book_id = uuid4()
    user_id = uuid4()
    member_data = {
        "id": str(member_id), "user_id": str(user_id), "membership_no": "MEM-TEST-1",
        "status": "ACTIVE", "is_active": True, "borrow_limit": 3,
    }

    def fake_get(url):
        if "/internal/members/" in url:
            return member_data
        if "/internal/copies/" in url:
            return {"id": str(copy_id), "book_id": str(book_id), "barcode": "BC-TEST",
                    "status": "AVAILABLE", "book_title": "Test Book",
                    "book_is_deleted": False}
        return {"amount": "0.00", "member_id": str(member_id)}

    posted_fines = []
    monkeypatch.setattr(circulation, "service_get", fake_get)
    monkeypatch.setattr(circulation, "service_patch", lambda url, data: {"status": data["status"]})

    def fake_post(url, data):
        posted_fines.append(data)
        return {
            "id": str(uuid4()), "loan_id": data["loan_id"],
            "member_id": data["member_id"], "amount": data["amount"],
            "reason": data["reason"], "is_paid": False, "paid_on": None,
        }

    monkeypatch.setattr(circulation, "service_post", fake_post)
    librarian_headers = {"Authorization": f"Bearer {access_token('LIBRARIAN')}"}
    member_headers = {"Authorization": f"Bearer {access_token('MEMBER', user_id)}"}

    issued = circulation_client.post("/loans/issue", headers=librarian_headers, json={
        "member_id": str(member_id), "copy_id": str(copy_id),
    })
    assert issued.status_code == 201
    loan_id = UUID(issued.json()["id"])

    session_factory = sessionmaker(bind=engine)
    with session_factory() as db:
        loan = db.get(Loan, loan_id)
        loan.due_on = datetime.now(timezone.utc) + timedelta(days=4)
        db.commit()

    renewed = circulation_client.post(f"/loans/{loan_id}/renew", headers=member_headers)
    assert renewed.status_code == 200
    assert renewed.json()["renewed_count"] == 1
    assert circulation_client.post(
        f"/loans/{loan_id}/renew", headers=member_headers
    ).status_code == 409

    monkeypatch.setattr(circulation, "member_for_user", lambda user: {
        **member_data, "id": str(uuid4()),
    })
    assert circulation_client.post(
        f"/loans/{loan_id}/renew", headers=member_headers
    ).status_code == 403
    monkeypatch.setattr(circulation, "member_for_user", lambda user: member_data)

    with session_factory() as db:
        loan = db.get(Loan, loan_id)
        today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        loan.due_on = today - timedelta(days=2)
        db.commit()
    returned = circulation_client.post(f"/loans/{loan_id}/return", headers=librarian_headers)
    assert returned.status_code == 200
    assert posted_fines[0]["amount"] == "10.00"
    assert circulation_client.post(
        f"/loans/{loan_id}/return", headers=librarian_headers
    ).status_code == 409


def test_issue_rejects_borrow_limit_and_unpaid_fine_threshold(
    circulation_client, access_token, monkeypatch,
):
    from microservices.circulation import services as circulation
    from microservices.circulation.database import engine
    from microservices.circulation.models import Loan

    librarian_headers = {"Authorization": f"Bearer {access_token('LIBRARIAN')}"}
    member_id = uuid4()
    existing_copy_id = uuid4()
    copy_id = uuid4()
    member_data = {
        "id": str(member_id), "membership_no": "MEM-LIMIT",
        "status": "ACTIVE", "is_active": True, "borrow_limit": 1,
    }

    def fake_get(url):
        if "/internal/members/" in url:
            return member_data
        if "/internal/copies/" in url:
            return {"id": str(copy_id), "book_id": str(uuid4()), "barcode": "BC-LIMIT",
                    "status": "AVAILABLE", "book_title": "Limited Book",
                    "book_is_deleted": False}
        return {"amount": "0.00", "member_id": str(member_id)}

    monkeypatch.setattr(circulation, "service_get", fake_get)
    monkeypatch.setattr(circulation, "service_patch", lambda url, data: {"status": data["status"]})

    session_factory = sessionmaker(bind=engine)
    with session_factory() as db:
        db.add(Loan(
            copy_id=existing_copy_id, book_id=uuid4(), member_id=member_id,
            membership_no="MEM-LIMIT", book_title="Already Borrowed",
            barcode="BC-OLD", issued_on=datetime.now(timezone.utc),
            due_on=datetime.now(timezone.utc) + timedelta(days=3),
        ))
        db.commit()
    limited = circulation_client.post("/loans/issue", headers=librarian_headers, json={
        "member_id": str(member_id), "copy_id": str(copy_id),
    })
    assert limited.status_code == 409

    member_data["borrow_limit"] = 3
    member_data["id"] = str(uuid4())
    monkeypatch.setattr(circulation, "service_get", lambda url: (
        {**member_data, "id": str(member_data["id"])}
        if "/internal/members/" in url else
        {"id": str(copy_id), "book_id": str(uuid4()), "barcode": "BC-FINE",
         "status": "AVAILABLE", "book_title": "Fine Book", "book_is_deleted": False}
        if "/internal/copies/" in url else
        {"amount": "500.00", "member_id": member_data["id"]}
    ))
    blocked = circulation_client.post("/loans/issue", headers=librarian_headers, json={
        "member_id": member_data["id"], "copy_id": str(copy_id),
    })
    assert blocked.status_code == 403
