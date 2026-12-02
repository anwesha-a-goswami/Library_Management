from pydantic import BaseModel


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
