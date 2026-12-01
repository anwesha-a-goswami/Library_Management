import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.security import OAuth2PasswordRequestForm
from jose import jwt
from passlib.context import CryptContext
from sqlalchemy import or_
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from microservices.common import (
    Principal, audit_write, install_error_handlers, require_internal_key, require_role, settings,
)
from .database import Base, engine, get_db
from .models import Member, MemberStatus, User, UserRole
from .schemas import (
    BorrowLimitResponse, BorrowLimitUpdate, LoginRequest, MemberPage, MemberResponse,
    PasswordChange, ProfileUpdate, RegisterRequest, RegisterResponse, TokenResponse,
    UserResponse,
)

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Auth & Membership Service", version="1.0.0", lifespan=lifespan)
install_error_handlers(app)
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


@app.post("/auth/register", status_code=201, response_model=RegisterResponse)
def register(data: RegisterRequest, db: Session = Depends(get_db)) -> dict:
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
        from microservices.common import logger
        logger.warning("login_failed")
        raise HTTPException(401, "Email or password is incorrect",
                            headers={"WWW-Authenticate": "Bearer"})
    from microservices.common import logger
    logger.info("login_success user_id=%s", user.id)
    return user


@app.post("/auth/login", response_model=TokenResponse)
def login(data: LoginRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    check_login_rate(request)
    user = authenticate(data.email, data.password, db)
    return {"access_token": issue_token(user), "token_type": "bearer",
            "expires_in_minutes": settings.access_token_minutes}


@app.post("/auth/token", response_model=TokenResponse)
def oauth_token(request: Request, form: OAuth2PasswordRequestForm = Depends(),
                db: Session = Depends(get_db)) -> dict:
    check_login_rate(request)
    user = authenticate(form.username, form.password, db)
    return {"access_token": issue_token(user), "token_type": "bearer",
            "expires_in_minutes": settings.access_token_minutes}


@app.get("/auth/me", response_model=UserResponse)
def my_account(user: Principal = Depends(require_role("LIBRARIAN", "MEMBER")),
               db: Session = Depends(get_db)) -> dict:
    account = db.get(User, user.id)
    if not account or not account.is_active:
        raise HTTPException(401, "Account is inactive")
    return {"id": str(account.id), "email": account.email, "full_name": account.full_name,
            "role": account.role.value, "is_active": account.is_active}


@app.post("/auth/change-password", status_code=204)
def change_password(data: PasswordChange, user: Principal = Depends(require_role("LIBRARIAN", "MEMBER")),
                    db: Session = Depends(get_db)) -> Response:
    account = db.get(User, user.id)
    if not account or not passwords.verify(data.current_password, account.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    account.password_hash = passwords.hash(data.new_password)
    db.commit()
    audit_write("password_changed", user.id)
    return Response(status_code=204)


@app.get("/members/me", response_model=MemberResponse)
def my_profile(user: Principal = Depends(require_role("MEMBER")),
               db: Session = Depends(get_db)) -> dict:
    return profile(member_for_user(db, user.id))


@app.put("/members/me", response_model=MemberResponse)
def update_profile(data: ProfileUpdate, user: Principal = Depends(require_role("MEMBER")),
                   db: Session = Depends(get_db)) -> dict:
    member = member_for_user(db, user.id)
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
    audit_write("member_profile_updated", user.id)
    return profile(member)


@app.get("/members", response_model=MemberPage)
def list_members(status: str | None = Query(None, max_length=20),
                 search: str | None = Query(None, max_length=120),
                 page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100),
                 sort_by: str = Query("name", pattern="^(name|created_at)$"),
                 order: str = Query("asc", pattern="^(asc|desc)$"),
                 user: Principal = Depends(require_role("LIBRARIAN")),
                 db: Session = Depends(get_db)) -> dict:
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
    return {"items": [profile(member) for member in rows], "total": total, "page": page, "size": size}


@app.get("/members/{member_id}", response_model=MemberResponse)
def get_member(member_id: UUID, user: Principal = Depends(require_role("LIBRARIAN")),
               db: Session = Depends(get_db)) -> dict:
    member = db.get(Member, member_id)
    if not member:
        raise HTTPException(404, "Member not found")
    return profile(member)


@app.patch("/members/{member_id}/borrow-limit", response_model=BorrowLimitResponse)
def update_borrow_limit(member_id: UUID, data: BorrowLimitUpdate,
                        user: Principal = Depends(require_role("LIBRARIAN")),
                        db: Session = Depends(get_db)) -> dict:
    member = db.get(Member, member_id)
    if not member:
        raise HTTPException(404, "Member not found")
    member.borrow_limit = data.borrow_limit
    db.commit()
    audit_write("borrow_limit_updated", user.id)
    return {"member_id": str(member.id), "borrow_limit": member.borrow_limit}


@app.post("/members/{member_id}/deactivate", status_code=204)
def deactivate_member(member_id: UUID, user: Principal = Depends(require_role("LIBRARIAN")),
                      db: Session = Depends(get_db)) -> Response:
    member = db.get(Member, member_id)
    if not member:
        raise HTTPException(404, "Member not found")
    member.status = MemberStatus.SUSPENDED
    member.user.is_active = False
    db.commit()
    audit_write("member_deactivated", user.id)
    return Response(status_code=204)


@app.post("/members/{member_id}/activate", response_model=MemberResponse)
def activate_member(member_id: UUID, user: Principal = Depends(require_role("LIBRARIAN")),
                    db: Session = Depends(get_db)) -> dict:
    member = db.get(Member, member_id)
    if not member:
        raise HTTPException(404, "Member not found")
    member.status = MemberStatus.ACTIVE
    member.user.is_active = True
    db.commit()
    audit_write("member_activated", user.id)
    return profile(member)


@app.get("/internal/members/{member_id}", dependencies=[Depends(require_internal_key)])
def internal_member(member_id: UUID, db: Session = Depends(get_db)) -> dict:
    member = db.get(Member, member_id)
    if not member:
        raise HTTPException(404, "Member not found")
    return {**profile(member), "user_id": str(member.user_id), "is_active": member.user.is_active}


@app.get("/internal/members/by-user/{user_id}", dependencies=[Depends(require_internal_key)])
def internal_member_by_user(user_id: UUID, db: Session = Depends(get_db)) -> dict:
    return internal_member(member_for_user(db, user_id).id, db)


@app.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    db.execute(text("SELECT 1"))
    return {"service": "auth-membership", "database": "ok"}
