from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=72)
    full_name: str = Field(min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    address: str | None = Field(default=None, max_length=250)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class PasswordChange(BaseModel):
    current_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=10, max_length=72)


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    phone: str | None = Field(default=None, max_length=20)
    address: str | None = Field(default=None, max_length=250)


class BorrowLimitUpdate(BaseModel):
    borrow_limit: int = Field(ge=1, le=20)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int


class RegisterResponse(BaseModel):
    id: str
    email: EmailStr
    membership_no: str


class UserResponse(BaseModel):
    id: str
    email: EmailStr
    full_name: str
    role: str
    is_active: bool


class MemberResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    membership_no: str
    full_name: str
    email: EmailStr
    phone: str | None
    address: str | None
    borrow_limit: int
    status: str


class MemberPage(BaseModel):
    items: list[MemberResponse]
    total: int
    page: int
    size: int


class BorrowLimitResponse(BaseModel):
    member_id: str
    borrow_limit: int
