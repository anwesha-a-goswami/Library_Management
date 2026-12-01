import enum
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Enum, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class LoanStatus(str, enum.Enum):
    ACTIVE = "ACTIVE"
    RETURNED = "RETURNED"


class Loan(Base):
    __tablename__ = "loans"
    __table_args__ = (
        CheckConstraint("renewed_count >= 0 AND renewed_count <= 1",
                        name="ck_loan_renewal_count"),
        Index("ix_loan_member_status", "member_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    copy_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    book_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    member_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)
    membership_no: Mapped[str] = mapped_column(String(32))
    book_title: Mapped[str] = mapped_column(String(200))
    barcode: Mapped[str] = mapped_column(String(32))
    issued_on: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    due_on: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    returned_on: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    renewed_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[LoanStatus] = mapped_column(Enum(LoanStatus), default=LoanStatus.ACTIVE, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
