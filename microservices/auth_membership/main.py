from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, Query, Request, Response
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from microservices.common import (
    Principal, install_error_handlers, require_internal_key, require_role,
)
from .database import Base, engine, get_db
from .schemas import (
    BorrowLimitResponse, BorrowLimitUpdate, LoginRequest, MemberPage, MemberResponse,
    PasswordChange, ProfileUpdate, RegisterRequest, RegisterResponse, TokenResponse,
    UserResponse,
)
from . import services

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Auth & Membership Service", version="1.0.0", lifespan=lifespan)
install_error_handlers(app)


@app.post("/auth/register", status_code=201, response_model=RegisterResponse)
def register(data: RegisterRequest, db: Session = Depends(get_db)) -> dict:
    return services.register_member(data, db)


@app.post("/auth/login", response_model=TokenResponse)
def login(data: LoginRequest, request: Request, db: Session = Depends(get_db)) -> dict:
    return services.login_user(data.email, data.password, request, db)


@app.post("/auth/token", response_model=TokenResponse)
def oauth_token(request: Request, form: OAuth2PasswordRequestForm = Depends(),
                db: Session = Depends(get_db)) -> dict:
    return services.login_user(form.username, form.password, request, db)


@app.get("/auth/me", response_model=UserResponse)
def my_account(user: Principal = Depends(require_role("LIBRARIAN", "MEMBER")),
               db: Session = Depends(get_db)) -> dict:
    return services.get_my_account(user.id, db)


@app.post("/auth/change-password", status_code=204)
def change_password(data: PasswordChange, user: Principal = Depends(require_role("LIBRARIAN", "MEMBER")),
                    db: Session = Depends(get_db)) -> Response:
    services.change_password(data, user.id, db)
    return Response(status_code=204)


@app.get("/members/me", response_model=MemberResponse)
def my_profile(user: Principal = Depends(require_role("MEMBER")),
               db: Session = Depends(get_db)) -> dict:
    return services.get_my_profile(user.id, db)


@app.put("/members/me", response_model=MemberResponse)
def update_profile(data: ProfileUpdate, user: Principal = Depends(require_role("MEMBER")),
                   db: Session = Depends(get_db)) -> dict:
    return services.update_member_profile(data, user.id, db)


@app.get("/members", response_model=MemberPage)
def list_members(status: str | None = Query(None, max_length=20),
                 search: str | None = Query(None, max_length=120),
                 page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100),
                 sort_by: str = Query("name", pattern="^(name|created_at)$"),
                 order: str = Query("asc", pattern="^(asc|desc)$"),
                 user: Principal = Depends(require_role("LIBRARIAN")),
                 db: Session = Depends(get_db)) -> dict:
    return services.list_members(status, search, page, size, sort_by, order, db)


@app.get("/members/{member_id}", response_model=MemberResponse)
def get_member(member_id: UUID, user: Principal = Depends(require_role("LIBRARIAN")),
               db: Session = Depends(get_db)) -> dict:
    return services.get_member(member_id, db)


@app.patch("/members/{member_id}/borrow-limit", response_model=BorrowLimitResponse)
def update_borrow_limit(member_id: UUID, data: BorrowLimitUpdate,
                        user: Principal = Depends(require_role("LIBRARIAN")),
                        db: Session = Depends(get_db)) -> dict:
    return services.update_borrow_limit(member_id, data, user.id, db)


@app.post("/members/{member_id}/deactivate", status_code=204)
def deactivate_member(member_id: UUID, user: Principal = Depends(require_role("LIBRARIAN")),
                      db: Session = Depends(get_db)) -> Response:
    services.deactivate_member(member_id, user.id, db)
    return Response(status_code=204)


@app.post("/members/{member_id}/activate", response_model=MemberResponse)
def activate_member(member_id: UUID, user: Principal = Depends(require_role("LIBRARIAN")),
                    db: Session = Depends(get_db)) -> dict:
    return services.activate_member(member_id, user.id, db)


@app.get("/internal/members/{member_id}", dependencies=[Depends(require_internal_key)])
def internal_member(member_id: UUID, db: Session = Depends(get_db)) -> dict:
    return services.get_internal_member(member_id, db)


@app.get("/internal/members/by-user/{user_id}", dependencies=[Depends(require_internal_key)])
def internal_member_by_user(user_id: UUID, db: Session = Depends(get_db)) -> dict:
    return services.get_internal_member_by_user(user_id, db)


@app.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    return services.health(db)
