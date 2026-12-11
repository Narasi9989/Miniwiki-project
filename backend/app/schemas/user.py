"""User schemas."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.enums import UserRole
from app.schemas.common import UTCDateTime
from app.utils.text import validate_password_strength


class UserBrief(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    role: UserRole


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    role: UserRole
    employee_id: str | None = None
    department: str | None = None
    created_at: UTCDateTime
    last_login_at: UTCDateTime | None = None


class UserCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120, examples=["Jane Doe"])
    email: EmailStr = Field(examples=["jane.doe@company.com"])
    password: str = Field(min_length=8, max_length=128, examples=["Secret123"])
    role: UserRole = UserRole.VIEWER

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Name must have at least 2 characters")
        return value

    @field_validator("password")
    @classmethod
    def _password_strength(cls, value: str) -> str:
        return validate_password_strength(value)


class UserUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    role: UserRole | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else value

    @field_validator("password")
    @classmethod
    def _password_strength(cls, value: str | None) -> str | None:
        return validate_password_strength(value) if value is not None else value


class ProfileUpdate(BaseModel):
    """Self-service profile edit (no role field - only an admin can change roles)."""

    name: str | None = Field(default=None, min_length=2, max_length=120)
    department: str | None = Field(default=None, max_length=100)

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str | None) -> str | None:
        return value.strip() if value is not None else value

    @field_validator("department")
    @classmethod
    def _strip_department(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None
