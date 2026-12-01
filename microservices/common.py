import os
import logging
from collections.abc import Generator
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import Depends, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, declarative_base, sessionmaker
from starlette.exceptions import HTTPException as StarletteHTTPException


class Settings(BaseSettings):
    secret_key: str = Field(min_length=32)
    internal_service_key: str = Field(min_length=32)
    api_base_url: str = "http://localhost:8000"
    auth_database_url: str = ""
    catalogue_database_url: str = ""
    circulation_database_url: str = ""
    fine_database_url: str = ""
    reporting_database_url: str = ""
    test_auth_database_url: str = ""
    test_catalogue_database_url: str = ""
    test_circulation_database_url: str = ""
    test_fine_database_url: str = ""
    test_reporting_database_url: str = ""
    access_token_minutes: int = Field(default=30, ge=1, le=1440)
    fine_per_day: Decimal = Field(default=Decimal("5.00"), gt=0)
    unpaid_fine_limit: Decimal = Field(default=Decimal("500.00"), ge=0)
    default_loan_days: int = Field(default=14, ge=1, le=365)
    renewal_days: int = Field(default=7, ge=1, le=365)
    login_rate_limit: int = Field(default=10, ge=1, le=1000)
    auth_service_url: str = "http://localhost:8001"
    catalogue_service_url: str = "http://localhost:8002"
    circulation_service_url: str = "http://localhost:8003"
    fine_service_url: str = "http://localhost:8004"
    reporting_service_url: str = "http://localhost:8005"
    gateway_port: int = 8000
    auth_port: int = 8001
    catalogue_port: int = 8002
    circulation_port: int = 8003
    fine_port: int = 8004
    reporting_port: int = 8005
    cors_origins: str = "http://localhost:3000"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger("library")
bearer_scheme = HTTPBearer(auto_error=False)


def database_for(environment_variable: str) -> tuple[Any, Any, Any]:
    setting_name = environment_variable.lower()
    url = os.getenv(environment_variable) or getattr(settings, setting_name, None)
    if not url:
        raise RuntimeError(f"{environment_variable} must be set")
    if not url.startswith("postgresql+psycopg://"):
        raise RuntimeError(f"{environment_variable} must use PostgreSQL with psycopg")
    engine = create_engine(url, pool_pre_ping=True)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base = declarative_base()

    def get_db() -> Generator[Session, None, None]:
        db = factory()
        try:
            yield db
        finally:
            db.close()

    return engine, Base, get_db


class Principal:
    def __init__(self, user_id: UUID, role: str):
        self.id = user_id
        self.role = role


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> Principal:
    if not credentials:
        raise HTTPException(status_code=401, detail="Authentication required",
                            headers={"WWW-Authenticate": "Bearer"})
    try:
        payload = jwt.decode(credentials.credentials, settings.secret_key, algorithms=["HS256"])
        return Principal(UUID(payload["sub"]), payload["role"])
    except (JWTError, KeyError, ValueError, TypeError):
        raise HTTPException(status_code=401, detail="Invalid or expired access token",
                            headers={"WWW-Authenticate": "Bearer"})


def require_role(*roles: str):
    def check(user: Principal = Depends(current_user)) -> Principal:
        if user.role not in roles:
            raise HTTPException(status_code=403, detail="You do not have permission")
        return user
    return check


def require_internal_key(x_internal_key: str | None = Header(default=None)) -> None:
    if not settings.internal_service_key or x_internal_key != settings.internal_service_key:
        raise HTTPException(status_code=403, detail="Internal service access only")


def internal_headers() -> dict[str, str]:
    return {"X-Internal-Key": settings.internal_service_key}


def audit_write(action: str, user_id: UUID | str) -> None:
    logger.info("audit action=%s user_id=%s", action, user_id)


def install_error_handlers(app) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(request: Request, exc: StarletteHTTPException):
        codes = {
            400: "bad_request", 401: "unauthorized", 403: "forbidden",
            404: "not_found", 409: "conflict", 422: "validation_error",
            429: "rate_limited",
        }
        detail = exc.detail
        if isinstance(detail, dict) and "code" in detail and "message" in detail:
            body = detail
        else:
            body = {"code": codes.get(exc.status_code, "http_error"),
                    "message": str(detail)}
        return JSONResponse(status_code=exc.status_code, content={"detail": body},
                            headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        errors = [{"field": ".".join(str(part) for part in item["loc"]),
                   "message": item["msg"]} for item in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": {
            "code": "validation_error", "message": "Request validation failed",
            "errors": errors,
        }})

    @app.exception_handler(IntegrityError)
    async def integrity_error_handler(request: Request, exc: IntegrityError):
        logger.warning("database_conflict path=%s", request.url.path)
        return JSONResponse(status_code=409, content={"detail": {
            "code": "database_conflict", "message": "The requested record conflicts with existing data",
        }})

    @app.exception_handler(SQLAlchemyError)
    async def database_error_handler(request: Request, exc: SQLAlchemyError):
        logger.error("database_error path=%s", request.url.path)
        return JSONResponse(status_code=500, content={"detail": {
            "code": "database_error", "message": "A database operation failed",
        }})

    @app.exception_handler(Exception)
    async def unexpected_error_handler(request: Request, exc: Exception):
        logger.error("unexpected_error path=%s error_type=%s",
                     request.url.path, type(exc).__name__)
        return JSONResponse(status_code=500, content={"detail": {
            "code": "internal_error", "message": "An unexpected server error occurred",
        }})
