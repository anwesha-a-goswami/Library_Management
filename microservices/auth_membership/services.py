import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException, Request
from jose import jwt
from passlib.context import CryptContext
from sqlalchemy import or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from microservices.common import audit_write, logger, settings
from .models import Member, MemberStatus, User, UserRole
from .schemas import (
    BorrowLimitUpdate, PasswordChange, ProfileUpdate, RegisterRequest,
)

passwords = CryptContext(schemes=["bcrypt"], deprecated="auto")
login_attempts: dict[str, list[datetime]] = {}


def issue_token(user: User) -> str:
    expiry = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_minutes)
    return jwt.encode({"sub": str(user.id), "role": user.role.value, "exp": expiry},
                      settings.secret_key, algorithm="HS256")


def profile(member: Member) -> dict:
    return {
        "id": str(member.id),
        "membership_no": member.membership_no,
        "full_name": member.user.full_name,
        "email": member.user.email,
        "phone": member.phone,
        "address": member.address,
        "borrow_limit": member.borrow_limit,
        "status": member.status.value,
    }


def member_for_user(db: Session, user_id: UUID) -> Member:
    member = db.query(Member).filter(Member.user_id == user_id).first()
    if not member:
        raise HTTPException(404, "Member profile not found")
    return member


def check_login_rate(request: Request) -> None:
    key = request.client.host if request.client else "unknown"
    now = datetime.now(timezone.utc)
    recent = [item for item in login_attempts.get(key, []) if now - item < timedelta(minutes=1)]
    if len(recent) >= settings.login_rate_limit:
        raise HTTPException(429, "Too many login attempts")
    recent.append(now)
    login_attempts[key] = recent


def register_member(data: RegisterRequest, db: Session) -> dict:
    email = data.email.lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "An account with this email already exists")
    user = User(email=email, password_hash=passwords.hash(data.password),
                full_name=data.full_name.strip(), role=UserRole.MEMBER)
    member = Member(membership_no="MEM-" + secrets.token_hex(5).upper(),
                    phone=data.phone, address=data.address)
    user.member = member
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists")
    audit_write("member_registered", user.id)
    return {"id": str(user.id), "email": user.email, "membership_no": member.membership_no}


def authenticate(email: str, password: str, db: Session) -> User:
    user = db.query(User).filter(User.email == email.lower()).first()
    if not user or not user.is_active or not passwords.verify(password, user.password_hash):
        logger.warning("login_failed")
        raise HTTPException(401, "Email or password is incorrect",
                            headers={"WWW-Authenticate": "Bearer"})
    logger.info("login_success user_id=%s", user.id)
    return user


def login_user(email: str, password: str, request: Request, db: Session) -> dict:
    check_login_rate(request)
    user = authenticate(email, password, db)
    return {"access_token": issue_token(user), "token_type": "bearer",
            "expires_in_minutes": settings.access_token_minutes}


def get_my_account(user_id: UUID, db: Session) -> dict:
    account = db.get(User, user_id)
    if not account or not account.is_active:
        raise HTTPException(401, "Account is inactive")
    return {"id": str(account.id), "email": account.email, "full_name": account.full_name,
            "role": account.role.value, "is_active": account.is_active}


def change_password(data: PasswordChange, user_id: UUID, db: Session) -> None:
    account = db.get(User, user_id)
    if not account or not passwords.verify(data.current_password, account.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    account.password_hash = passwords.hash(data.new_password)
    db.commit()
    audit_write("password_changed", user_id)


def get_my_profile(user_id: UUID, db: Session) -> dict:
    return profile(member_for_user(db, user_id))


def update_member_profile(data: ProfileUpdate, user_id: UUID, db: Session) -> dict:
    member = member_for_user(db, user_id)
    values = data.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(422, "Provide at least one profile field")
    for key, value in values.items():
        if key == "full_name":
            member.user.full_name = value.strip()
        else:
            setattr(member, key, value)
    db.commit()
    db.refresh(member)
    audit_write("member_profile_updated", user_id)
    return profile(member)


def list_members(status: str | None, search: str | None, page: int, size: int,
                 sort_by: str, order: str, db: Session) -> dict:
    query = db.query(Member).options(joinedload(Member.user)).join(User)
    if status:
        try:
            query = query.filter(Member.status == MemberStatus(status.upper()))
        except ValueError:
            raise HTTPException(422, "Invalid member status")
    if search:
        term = f"%{search}%"
        query = query.filter(or_(User.full_name.ilike(term), User.email.ilike(term),
                                 Member.membership_no.ilike(term)))
    column = User.full_name if sort_by == "name" else Member.created_at
    query = query.order_by(column.desc() if order == "desc" else column.asc())
    total = query.count()
    rows = query.offset((page - 1) * size).limit(size).all()
    return {"items": [profile(member) for member in rows],
            "total": total, "page": page, "size": size}


def get_member(member_id: UUID, db: Session) -> dict:
    member = db.get(Member, member_id)
    if not member:
        raise HTTPException(404, "Member not found")
    return profile(member)


def update_borrow_limit(member_id: UUID, data: BorrowLimitUpdate, user_id: UUID,
                        db: Session) -> dict:
    member = db.get(Member, member_id)
    if not member:
        raise HTTPException(404, "Member not found")
    member.borrow_limit = data.borrow_limit
    db.commit()
    audit_write("borrow_limit_updated", user_id)
    return {"member_id": str(member.id), "borrow_limit": member.borrow_limit}


def deactivate_member(member_id: UUID, user_id: UUID, db: Session) -> None:
    member = db.get(Member, member_id)
    if not member:
        raise HTTPException(404, "Member not found")
    member.status = MemberStatus.SUSPENDED
    member.user.is_active = False
    db.commit()
    audit_write("member_deactivated", user_id)


def activate_member(member_id: UUID, user_id: UUID, db: Session) -> dict:
    member = db.get(Member, member_id)
    if not member:
        raise HTTPException(404, "Member not found")
    member.status = MemberStatus.ACTIVE
    member.user.is_active = True
    db.commit()
    audit_write("member_activated", user_id)
    return profile(member)


def get_internal_member(member_id: UUID, db: Session) -> dict:
    member = db.get(Member, member_id)
    if not member:
        raise HTTPException(404, "Member not found")
    return {**profile(member), "user_id": str(member.user_id), "is_active": member.user.is_active}


def get_internal_member_by_user(user_id: UUID, db: Session) -> dict:
    member = member_for_user(db, user_id)
    return get_internal_member(member.id, db)


def health(db: Session) -> dict:
    db.execute(text("SELECT 1"))
    return {"service": "auth-membership", "database": "ok"}
