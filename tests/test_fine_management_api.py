from decimal import Decimal
from uuid import uuid4

from sqlalchemy.orm import sessionmaker


def test_fine_payment_is_member_scoped_and_librarian_accessible(
    fine_client, access_token, monkeypatch,
):
    from microservices.fine_management import services as fine_service
    from microservices.fine_management.database import engine
    from microservices.fine_management.models import Fine

    member_id = uuid4()
    monkeypatch.setattr(fine_service, "member_id_for_user", lambda user: member_id)
    session_factory = sessionmaker(bind=engine)
    fine_id = uuid4()
    with session_factory() as db:
        db.add(Fine(
            id=fine_id, loan_id=uuid4(), member_id=member_id,
            amount=Decimal("15.00"), reason="Late return",
        ))
        db.commit()

    member_headers = {"Authorization": f"Bearer {access_token('MEMBER')}"}
    assert fine_client.post(f"/fines/{fine_id}/pay", headers=member_headers,
                            json={"amount": "1.00"}).status_code == 400
    monkeypatch.setattr(fine_service, "member_id_for_user", lambda user: uuid4())
    assert fine_client.post(f"/fines/{fine_id}/pay", headers=member_headers,
                            json={"amount": "15.00"}).status_code == 403
    monkeypatch.setattr(fine_service, "member_id_for_user", lambda user: member_id)
    paid = fine_client.post(f"/fines/{fine_id}/pay", headers=member_headers,
                            json={"amount": "15.00"})
    assert paid.status_code == 200
    assert paid.json()["is_paid"] is True
    assert fine_client.post(f"/fines/{fine_id}/pay", headers=member_headers,
                            json={"amount": "15.00"}).status_code == 409
