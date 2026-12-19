from datetime import datetime
from typing import Annotated, Any
import uuid

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, HttpUrl

class User_Base(BaseModel):
    email:EmailStr
    password:str=Field(min_length=8)

class Register_Response(BaseModel):
    model_config=ConfigDict(from_attributes=True)
    id:uuid.UUID
    email:EmailStr
    created_at:datetime

class Login(User_Base):
    pass

class Register_User(User_Base):
    confirm_password:str=Field(min_length=8)

def check_github_domain(url: HttpUrl) -> HttpUrl:
    if (
        url.scheme != "https"
        or url.host != "github.com"
        or url.port != 443
        or url.username is not None
        or url.password is not None
        or url.query is not None
        or url.fragment is not None
        or len(url.path.strip("/").split("/")) != 2
    ):
        raise ValueError(
            "Enter a repository URL in the form https://github.com/owner/repository"
        )
    return url


GitHubUrl = Annotated[HttpUrl, AfterValidator(check_github_domain)]


class Project(BaseModel):
    repo_url: GitHubUrl


class AskQuestion(BaseModel):
    question: str = Field(min_length=1, max_length=4000)


class RepositoryResponse(BaseModel):
    id: uuid.UUID
    repo_url: str
    owner: str
    name: str
    description: str | None
    default_branch: str | None
    status: str
    total_files: int
    total_chunks: int
    conversation_id: uuid.UUID | None
    created_at: datetime
    indexed_at: datetime | None


class RepositoryIngestionResponse(BaseModel):
    repository: RepositoryResponse
    ingestion_id: uuid.UUID
    message: str


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    sources: list[dict[str, Any]]
    created_at: datetime


class ConversationMessagesResponse(BaseModel):
    conversation_id: uuid.UUID
    messages: list[MessageResponse]


class QuestionResponse(BaseModel):
    user_message: MessageResponse
    assistant_message: MessageResponse



    