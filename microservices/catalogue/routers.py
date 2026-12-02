from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from microservices.common import Principal, require_internal_key, require_role
from .database import get_db
from .schemas import (
    BookCreate, BookPage, BookResponse, BookUpdate, CopiesResponse,
    CopyCreate, CopyStatusUpdate,
)
from . import services

router = APIRouter()


@router.post("/books", status_code=201, response_model=BookResponse)
def create_book(data: BookCreate, user: Principal = Depends(require_role("LIBRARIAN")),
                db: Session = Depends(get_db)) -> dict:
    return services.create_book(data, user.id, db)


@router.get("/books", response_model=BookPage)
def list_books(title: str | None = Query(None, max_length=200),
               author: str | None = Query(None, max_length=120),
               category: str | None = Query(None, max_length=80),
               page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100),
               sort_by: str = Query("title", pattern="^(title|created_at)$"),
               order: str = Query("asc", pattern="^(asc|desc)$"),
               user: Principal = Depends(require_role("LIBRARIAN", "MEMBER")),
               db: Session = Depends(get_db)) -> dict:
    return services.list_books(title, author, category, page, size, sort_by, order, db)


@router.get("/books/{book_id}", response_model=BookResponse)
def book_details(book_id: UUID, user: Principal = Depends(require_role("LIBRARIAN", "MEMBER")),
                 db: Session = Depends(get_db)) -> dict:
    return services.get_book_details(book_id, db)


@router.put("/books/{book_id}", response_model=BookResponse)
def update_book(book_id: UUID, data: BookUpdate,
                user: Principal = Depends(require_role("LIBRARIAN")),
                db: Session = Depends(get_db)) -> dict:
    return services.update_book(book_id, data, user.id, db)


@router.delete("/books/{book_id}", status_code=204)
def delete_book(book_id: UUID, user: Principal = Depends(require_role("LIBRARIAN")),
                db: Session = Depends(get_db)) -> Response:
    services.delete_book(book_id, user.id, db)
    return Response(status_code=204)


@router.post("/books/{book_id}/copies", status_code=201, response_model=CopiesResponse)
def add_copies(book_id: UUID, data: CopyCreate,
               user: Principal = Depends(require_role("LIBRARIAN")),
               db: Session = Depends(get_db)) -> dict:
    return services.add_copies(book_id, data, user.id, db)


@router.get("/internal/copies/{copy_id}", dependencies=[Depends(require_internal_key)])
def internal_copy(copy_id: UUID, db: Session = Depends(get_db)) -> dict:
    return services.get_internal_copy(copy_id, db)


@router.patch("/internal/copies/{copy_id}/status", dependencies=[Depends(require_internal_key)])
def set_copy_status(copy_id: UUID, data: CopyStatusUpdate, db: Session = Depends(get_db)) -> dict:
    return services.set_copy_status(copy_id, data, db)


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    return services.health(db)
