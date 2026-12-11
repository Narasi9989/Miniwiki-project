"""Authentication schemas."""

from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator

from app.models.enums import UserRole
from app.schemas.user import UserOut
from app.utils.text import validate_password_strength


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120, examples=["Jane Doe"])
    email: EmailStr = Field(examples=["jane.doe@company.com"])
    employee_id: str | None = Field(default=None, max_length=50, examples=["EMP-1042"])
    department: str | None = Field(default=None, max_length=100, examples=["Engineering"])
    password: str = Field(min_length=8, max_length=128, examples=["Secret123"])
    confirm_password: str | None = Field(default=None, min_length=8, max_length=128)
    # Self-service role selection, for demo/evaluation purposes. Defaults to the least-privileged role.
    role: UserRole = UserRole.VIEWER

    @field_validator("name")
    @classmethod
    def _strip_name(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("Name must have at least 2 characters")
        return value

    @field_validator("employee_id", "department")
    @classmethod
    def _strip_optional(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None

    @field_validator("password")
    @classmethod
    def _password_strength(cls, value: str) -> str:
        return validate_password_strength(value)

    @model_validator(mode="after")
    def _passwords_match(self) -> "RegisterRequest":
        if self.confirm_password is not None and self.confirm_password != self.password:
            raise ValueError("Passwords do not match")
        return self


class LoginRequest(BaseModel):
    email: EmailStr = Field(examples=["narasimha.admin@miniwiki.com"])
    password: str = Field(min_length=1, max_length=128, examples=["Admin@123"])


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _password_strength(cls, value: str) -> str:
        return validate_password_strength(value)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _password_strength(cls, value: str) -> str:
        return validate_password_strength(value)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut
