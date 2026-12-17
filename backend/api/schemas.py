from typing import Any, Literal

from pydantic import BaseModel,Field,EmailStr,ConfigDict,HttpUrl,field_validator
import uuid
from datetime import datetime



class UserBase(BaseModel):
    email:EmailStr
    password:str=Field(min_length=8)


class UserCreate(UserBase):
    pass

class UserResponse(BaseModel):
    model_config=ConfigDict(from_attributes=True)

    id:uuid.UUID
    email:EmailStr
    created_at:datetime


class RepositoryBase(BaseModel):
    owner:str
    repo:str
    description:str | None = None
    branch:str
    repo_url:str
    language:str | None=None
    repo_size:int



class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    conversation_id: str
    user_id: str
    repo_id: str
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

    message_id: str
    conversation_id: str
    order_index: int
    role: Literal["user", "assistant"]
    content: str
    sources: list[dict[str, Any]] | None
    created_at: datetime


class ChatTurnResponse(BaseModel):
    conversation_id: str
    user_message: MessageResponse
    assistant_message: MessageResponse


class RepositoryRequest(BaseModel):
    
    repo_url: HttpUrl

    @field_validator("repo_url")
    @classmethod
    def validate_github_url(cls, value):

        if value.host != "github.com":
            raise ValueError("Only GitHub URLs are allowed")

        parts = value.path.strip("/").split("/")

        if len(parts) != 2 or not all(parts):
            raise ValueError("Enter a valid GitHub repository URL")

        return value


class RepositoryResponse(RepositoryBase):
    model_config=ConfigDict(from_attributes=True)

    repo_id:str
    user_id:str
    conversation_id: str | None = None
    date_posted:datetime


class LoginBase(BaseModel):
    email:EmailStr

class LoginUser(LoginBase):
    password:str=Field(min_length=8)

class LoginResponse(LoginBase):
    id: uuid.UUID
    access_token: str
    token_type: str = "bearer"
    expires_in: int

