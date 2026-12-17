from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl, field_validator


class UserBase(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)


class UserCreate(UserBase):
    pass


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    created_at: datetime


class RepositoryRequest(BaseModel):
    repo_url: HttpUrl

    @field_validator("repo_url")
    @classmethod
    def validate_github_url(cls, value: HttpUrl) -> HttpUrl:
        if value.host != "github.com":
            raise ValueError("Only GitHub URLs are allowed")

        parts = [part for part in (value.path or "").strip("/").split("/") if part]

        if len(parts) != 2:
            raise ValueError("Enter a valid GitHub repository URL")

        return value


class RepositoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    owner: str
    name: str
    description: str | None = None
    repo_url: str
    language: str | None = None
    stargazers_count: int = 0
    size_kb: int = 0
    default_branch: str | None = None
    commit_sha: str | None = None
    status: Literal["pending", "processing", "ready", "failed"] = "pending"
    total_chunks: int = 0
    error_message: str | None = None
    created_at: datetime
    indexed_at: datetime | None = None


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    repository_id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=12000)

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message cannot be blank")
        return value


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    sources: list[dict[str, Any]] | None = None
    created_at: datetime


class ChatTurnResponse(BaseModel):
    conversation_id: uuid.UUID
    user_message: MessageResponse
    assistant_message: MessageResponse


class LoginBase(BaseModel):
    email: EmailStr


class LoginUser(LoginBase):
    password: str = Field(min_length=8)


class LoginResponse(LoginBase):
    id: uuid.UUID
    access_token: str
    token_type: str = "bearer"
    expires_in: int