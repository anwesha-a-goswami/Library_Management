import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from microservices.common import (
    Principal, audit_write, install_error_handlers, require_internal_key, require_role,
)
from .database import Base, engine, get_db
from .models import Author, Book, BookCopy, Category, CopyStatus
from .schemas import (
    BookCreate, BookPage, BookResponse, BookUpdate, CopiesResponse,
    CopyCreate, CopyStatusUpdate,
)

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Catalogue Service", version="1.0.0", lifespan=lifespan)
install_error_handlers(app)


def book_output(book: Book) -> dict:
    available = sum(copy.status == CopyStatus.AVAILABLE for copy in book.copies)
    return {
        "id": str(book.id), "isbn": book.isbn, "title": book.title,
        "author": book.author.name, "category": book.category.name,
        "publisher": book.publisher, "published_year": book.published_year,
        "available_copies": available,
    }


def get_book(db: Session, book_id: UUID) -> Book:
    book = db.query(Book).options(
        joinedload(Book.author), joinedload(Book.category), selectinload(Book.copies)
    ).filter(Book.id == book_id).first()
    if not book or book.is_deleted:
        raise HTTPException(404, "Book not found")
    return book


def get_or_create_name(db: Session, model, name: str):
    clean_name = name.strip()
    row = db.query(model).filter(model.name.ilike(clean_name)).first()
    if row:
        return row
    row = model(name=clean_name)
    db.add(row)
    db.flush()
    return row


@app.post("/books", status_code=201, response_model=BookResponse)
def create_book(data: BookCreate, user: Principal = Depends(require_role("LIBRARIAN")),
                db: Session = Depends(get_db)) -> dict:
    if db.query(Book).filter(Book.isbn == data.isbn).first():
        raise HTTPException(409, "This ISBN is already in the catalogue")
    book = Book(isbn=data.isbn, title=data.title.strip(),
                author=get_or_create_name(db, Author, data.author_name),
                category=get_or_create_name(db, Category, data.category_name),
                publisher=data.publisher, published_year=data.published_year)
    db.add(book)
    try:
        db.commit()
        db.refresh(book)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "A book with this ISBN already exists")
    audit_write("book_created", user.id)
    return book_output(book)


@app.get("/books", response_model=BookPage)
def list_books(title: str | None = Query(None, max_length=200),
               author: str | None = Query(None, max_length=120),
               category: str | None = Query(None, max_length=80),
               page: int = Query(1, ge=1), size: int = Query(10, ge=1, le=100),
               sort_by: str = Query("title", pattern="^(title|created_at)$"),
               order: str = Query("asc", pattern="^(asc|desc)$"),
               user: Principal = Depends(require_role("LIBRARIAN", "MEMBER")),
               db: Session = Depends(get_db)) -> dict:
    query = db.query(Book).options(
        joinedload(Book.author), joinedload(Book.category), selectinload(Book.copies)
    ).join(Author).join(Category).filter(Book.is_deleted.is_(False))
    if title:
        query = query.filter(Book.title.ilike(f"%{title}%"))
    if author:
        query = query.filter(Author.name.ilike(f"%{author}%"))
    if category:
        query = query.filter(Category.name.ilike(f"%{category}%"))
    column = Book.title if sort_by == "title" else Book.created_at
    query = query.order_by(column.desc() if order == "desc" else column.asc())
    total = query.count()
    books = query.offset((page - 1) * size).limit(size).all()
    return {"items": [book_output(book) for book in books], "total": total, "page": page, "size": size}


@app.get("/books/{book_id}", response_model=BookResponse)
def book_details(book_id: UUID, user: Principal = Depends(require_role("LIBRARIAN", "MEMBER")),
                 db: Session = Depends(get_db)) -> dict:
    return book_output(get_book(db, book_id))


@app.put("/books/{book_id}", response_model=BookResponse)
def update_book(book_id: UUID, data: BookUpdate,
                user: Principal = Depends(require_role("LIBRARIAN")),
                db: Session = Depends(get_db)) -> dict:
    book = get_book(db, book_id)
    values = data.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(422, "Provide at least one field to update")
    for key, value in values.items():
        if key == "author_name":
            book.author = get_or_create_name(db, Author, value)
        elif key == "category_name":
            book.category = get_or_create_name(db, Category, value)
        else:
            setattr(book, key, value.strip() if isinstance(value, str) else value)
    db.commit()
    db.refresh(book)
    audit_write("book_updated", user.id)
    return book_output(book)


@app.delete("/books/{book_id}", status_code=204)
def delete_book(book_id: UUID, user: Principal = Depends(require_role("LIBRARIAN")),
                db: Session = Depends(get_db)) -> Response:
    book = get_book(db, book_id)
    book.is_deleted = True
    db.commit()
    audit_write("book_soft_deleted", user.id)
    return Response(status_code=204)


@app.post("/books/{book_id}/copies", status_code=201, response_model=CopiesResponse)
def add_copies(book_id: UUID, data: CopyCreate,
               user: Principal = Depends(require_role("LIBRARIAN")),
               db: Session = Depends(get_db)) -> dict:
    book = get_book(db, book_id)
    copies = [
        BookCopy(book_id=book.id, barcode="BC-" + secrets.token_hex(6).upper(),
                 shelf_location=data.shelf_location)
        for _ in range(data.quantity)
    ]
    db.add_all(copies)
    db.commit()
    audit_write("copies_created", user.id)
    return {"created": len(copies), "copies": [
        {"id": str(copy.id), "barcode": copy.barcode, "status": copy.status.value}
        for copy in copies
    ]}


@app.get("/internal/copies/{copy_id}", dependencies=[Depends(require_internal_key)])
def internal_copy(copy_id: UUID, db: Session = Depends(get_db)) -> dict:
    copy = db.get(BookCopy, copy_id)
    if not copy:
        raise HTTPException(404, "Book copy not found")
    return {"id": str(copy.id), "book_id": str(copy.book_id), "barcode": copy.barcode,
            "status": copy.status.value, "book_title": copy.book.title,
            "book_is_deleted": copy.book.is_deleted}


@app.patch("/internal/copies/{copy_id}/status", dependencies=[Depends(require_internal_key)])
def set_copy_status(copy_id: UUID, data: CopyStatusUpdate, db: Session = Depends(get_db)) -> dict:
    try:
        status = CopyStatus(data.status)
    except ValueError:
        raise HTTPException(422, "Invalid copy status")
    copy = db.get(BookCopy, copy_id)
    if not copy:
        raise HTTPException(404, "Book copy not found")
    if copy.status == status:
        return {"id": str(copy_id), "status": status.value}
    expected = CopyStatus.AVAILABLE if status == CopyStatus.ISSUED else CopyStatus.ISSUED
    changed = db.execute(
        update(BookCopy).where(BookCopy.id == copy_id, BookCopy.status == expected)
        .values(status=status)
    )
    if not changed.rowcount:
        db.rollback()
        raise HTTPException(409, "Copy status changed; reload and try again")
    db.commit()
    return {"id": str(copy_id), "status": status.value}


@app.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    from sqlalchemy import text
    db.execute(text("SELECT 1"))
    return {"service": "catalogue", "database": "ok"}
