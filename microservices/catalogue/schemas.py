from pydantic import BaseModel, Field


class BookCreate(BaseModel):
    isbn: str = Field(min_length=10, max_length=20, pattern=r"^[0-9Xx-]+$")
    title: str = Field(min_length=1, max_length=200)
    author_name: str = Field(min_length=1, max_length=120)
    category_name: str = Field(min_length=1, max_length=80)
    publisher: str | None = Field(default=None, max_length=120)
    published_year: int | None = Field(default=None, ge=1000, le=2100)


class BookUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    author_name: str | None = Field(default=None, min_length=1, max_length=120)
    category_name: str | None = Field(default=None, min_length=1, max_length=80)
    publisher: str | None = Field(default=None, max_length=120)
    published_year: int | None = Field(default=None, ge=1000, le=2100)


class CopyCreate(BaseModel):
    quantity: int = Field(ge=1, le=100)
    shelf_location: str | None = Field(default=None, max_length=40)


class CopyStatusUpdate(BaseModel):
    status: str


class BookResponse(BaseModel):
    id: str
    isbn: str
    title: str
    author: str
    category: str
    publisher: str | None
    published_year: int | None
    available_copies: int


class BookPage(BaseModel):
    items: list[BookResponse]
    total: int
    page: int
    size: int


class CopyResponse(BaseModel):
    id: str
    barcode: str
    status: str


class CopiesResponse(BaseModel):
    created: int
    copies: list[CopyResponse]
