from uuid import UUID
from datetime import datetime
from pydantic import BaseModel


class IssueRequest(BaseModel):
    member_id: UUID
    copy_id: UUID


class LoanResponse(BaseModel):
    id: str
    member_id: str
    copy_id: str
    book_title: str
    membership_no: str
    barcode: str
    issued_on: datetime
    due_on: datetime
    returned_on: datetime | None
    renewed_count: int
    status: str


class LoanPage(BaseModel):
    items: list[LoanResponse]
    total: int
    page: int
    size: int


class FineSummary(BaseModel):
    id: str
    loan_id: str
    member_id: str
    amount: str
    reason: str
    is_paid: bool
    paid_on: datetime | None


class ReturnResponse(BaseModel):
    loan_id: str
    status: str
    fine: FineSummary | None


class RenewResponse(BaseModel):
    id: str
    due_on: datetime
    renewed_count: int


class OverdueLoan(BaseModel):
    loan_id: str
    member_id: str
    membership_no: str
    book: str
    due_on: datetime


class OverduePage(BaseModel):
    items: list[OverdueLoan]
    total: int
    page: int
    size: int


class MostBorrowedReportItem(BaseModel):
    title: str
    borrow_count: int


class MemberActivityReportItem(BaseModel):
    membership_no: str
    loan_count: int


class MostBorrowedReportPage(BaseModel):
    items: list[MostBorrowedReportItem]
    total: int
    page: int
    size: int


class MemberActivityReportPage(BaseModel):
    items: list[MemberActivityReportItem]
    total: int
    page: int
    size: int
