from decimal import Decimal
from datetime import datetime
from pydantic import BaseModel, Field


class FineCreate(BaseModel):
    loan_id: str
    member_id: str
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    reason: str = Field(min_length=1, max_length=200)


class FinePayment(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)


class FineResponse(BaseModel):
    id: str
    loan_id: str
    member_id: str
    amount: str
    reason: str
    is_paid: bool
    paid_on: datetime | None


class FinePage(BaseModel):
    items: list[FineResponse]
    total: int
    page: int
    size: int


class MemberFinePage(FinePage):
    total_outstanding: str


class OutstandingFine(BaseModel):
    member_id: str
    amount: str
