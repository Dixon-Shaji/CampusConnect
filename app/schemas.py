"""Pydantic validation models for API requests and responses."""

import re
from typing import Optional
from pydantic import BaseModel, Field, field_validator

from app.config import VALID_ANNOUNCEMENT_TYPES, VALID_CATEGORIES, VALID_STATUSES

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=80)
    email: str = Field(..., min_length=5, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)
    department: str = Field(default="General", min_length=2, max_length=60)

    @field_validator("name", "department")
    @classmethod
    def strip_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_RE.match(cleaned):
            raise ValueError("Please provide a valid email address.")
        return cleaned


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class CreateComplaintRequest(BaseModel):
    category: str
    title: str = Field(..., min_length=4, max_length=140)
    location: str = Field(..., min_length=2, max_length=120)
    description: str = Field(..., min_length=10, max_length=2000)
    image_data: Optional[str] = Field(default=None)

    @field_validator("title", "location", "description")
    @classmethod
    def clean_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned

    @field_validator("category")
    @classmethod
    def validate_category(cls, value: str) -> str:
        if value not in VALID_CATEGORIES:
            raise ValueError(f"Category must be one of: {', '.join(VALID_CATEGORIES)}")
        return value


class UpdateComplaintStatusRequest(BaseModel):
    status: str
    admin_remark: Optional[str] = Field(default="", max_length=1000)

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        if value not in VALID_STATUSES:
            raise ValueError(f"Status must be one of: {', '.join(VALID_STATUSES)}")
        return value

    @field_validator("admin_remark")
    @classmethod
    def clean_remark(cls, value: Optional[str]) -> str:
        return (value or "").strip()


class CreateAnnouncementRequest(BaseModel):
    title: str = Field(..., min_length=4, max_length=150)
    kind: str = Field(default="Announcement")
    content: str = Field(..., min_length=8, max_length=2500)
    event_date: Optional[str] = Field(default=None, max_length=30)

    @field_validator("title", "content")
    @classmethod
    def clean_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be blank.")
        return cleaned

    @field_validator("kind")
    @classmethod
    def validate_kind(cls, value: str) -> str:
        if value not in VALID_ANNOUNCEMENT_TYPES:
            raise ValueError(f"Type must be one of: {', '.join(VALID_ANNOUNCEMENT_TYPES)}")
        return value

    @field_validator("event_date")
    @classmethod
    def clean_date(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None
