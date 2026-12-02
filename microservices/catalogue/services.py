import secrets
from typing import TypeVar
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from microservices.common import audit_write
from .models import Author, Book, BookCopy, Category, CopyStatus
from .schemas import BookCreate, BookUpdate, CopyCreate, CopyStatusUpdate

NameModel = TypeVar("NameModel", Author, Category)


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


def get_or_create_name(db: Session, model: type[NameModel], name: str) -> NameModel:
    clean_name = name.strip()
    row = db.query(model).filter(model.name.ilike(clean_name)).first()
    if row:
        return row
    row = model(name=clean_name)
    db.add(row)
    db.flush()
    return row


def create_book(data: BookCreate, user_id: UUID, db: Session) -> dict:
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
    audit_write("book_created", user_id)
    return book_output(book)


def list_books(title: str | None, author: str | None, category: str | None,
               page: int, size: int, sort_by: str, order: str, db: Session) -> dict:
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
    return {"items": [book_output(book) for book in books],
            "total": total, "page": page, "size": size}


def get_book_details(book_id: UUID, db: Session) -> dict:
    return book_output(get_book(db, book_id))


def update_book(book_id: UUID, data: BookUpdate, user_id: UUID, db: Session) -> dict:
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
    audit_write("book_updated", user_id)
    return book_output(book)


def delete_book(book_id: UUID, user_id: UUID, db: Session) -> None:
    book = get_book(db, book_id)
    book.is_deleted = True
    db.commit()
    audit_write("book_soft_deleted", user_id)


def add_copies(book_id: UUID, data: CopyCreate, user_id: UUID, db: Session) -> dict:
    book = get_book(db, book_id)
    copies = [
        BookCopy(book_id=book.id, barcode="BC-" + secrets.token_hex(6).upper(),
                 shelf_location=data.shelf_location)
        for _ in range(data.quantity)
    ]
    db.add_all(copies)
    db.commit()
    audit_write("copies_created", user_id)
    return {"created": len(copies), "copies": [
        {"id": str(copy.id), "barcode": copy.barcode, "status": copy.status.value}
        for copy in copies
    ]}


def get_internal_copy(copy_id: UUID, db: Session) -> dict:
    copy = db.get(BookCopy, copy_id)
    if not copy:
        raise HTTPException(404, "Book copy not found")
    return {"id": str(copy.id), "book_id": str(copy.book_id), "barcode": copy.barcode,
            "status": copy.status.value, "book_title": copy.book.title,
            "book_is_deleted": copy.book.is_deleted}


def set_copy_status(copy_id: UUID, data: CopyStatusUpdate, db: Session) -> dict:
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


def health(db: Session) -> dict:
    db.execute(text("SELECT 1"))
    return {"service": "catalogue", "database": "ok"}
