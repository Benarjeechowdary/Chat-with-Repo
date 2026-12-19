import os
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import jwt
from fastapi import FastAPI,status,HTTPException,Depends,Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.concurrency import run_in_threadpool
from .schemas import (
    AskQuestion,
    ConversationMessagesResponse,
    Login,
    Project,
    QuestionResponse,
    Register_Response,
    Register_User,
    RepositoryIngestionResponse,
    RepositoryResponse,
)
from .password import hash_password,verify_password

from backend.database.database import engine, get_db
from backend.database.models import (
    Conversation,
    IngestionJob,
    Message,
    Repository,
    User,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from typing import Annotated




@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        yield
    finally:
        await engine.dispose()


app = FastAPI(lifespan=lifespan)

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"
templates = Jinja2Templates(directory=str(FRONTEND_DIR / "templates"))

JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY")
if not JWT_SECRET_KEY or len(JWT_SECRET_KEY) < 32:
    raise RuntimeError(
        "Set JWT_SECRET_KEY to a random value of at least 32 characters."
    )

JWT_ALGORITHM = "HS256"
JWT_LIFETIME = timedelta(hours=1)
JWT_COOKIE_NAME = "access_token"
JWT_COOKIE_SECURE = os.getenv("JWT_COOKIE_SECURE", "false").lower() == "true"

frontend_origins = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:5500,http://127.0.0.1:5500",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=frontend_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type"],
)

PUBLIC_ROUTES = {
    ("GET", "/"),
    ("GET", "/login"),
    ("GET", "/register"),
    ("POST", "/login"),
    ("POST", "/register"),
    ("POST", "/logout"),
}


def authentication_required_response(request: Request, clear_cookie: bool = False):
    if request.method == "GET":
        response = RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    else:
        response = JSONResponse(
            status_code=status.HTTP_401_UNAUTHORIZED,
            content={"detail": "Authentication required"},
        )

    if clear_cookie:
        response.delete_cookie(JWT_COOKIE_NAME, path="/")

    return response


@app.middleware("http")
async def require_authentication(request: Request, call_next):
    route = (request.method, request.url.path)
    if (
        request.method == "OPTIONS"
        or route in PUBLIC_ROUTES
        or request.url.path == "/static"
        or request.url.path.startswith("/static/")
    ):
        return await call_next(request)

    token = request.cookies.get(JWT_COOKIE_NAME)
    if not token:
        return authentication_required_response(request)

    try:
        claims = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        request.state.user_id = claims["sub"]
    except (jwt.PyJWTError, KeyError):
        return authentication_required_response(request, clear_cookie=True)

    return await call_next(request)


app.mount(
    "/static",
    StaticFiles(directory=str(FRONTEND_DIR / "static")),
    name="static",
)


@app.get('/')
def home(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={},
    )



@app.get('/login')
def login(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={},
    )

@app.get('/register')
def register(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="signup.html",
        context={},
    )


def authenticated_user_id(request: Request) -> uuid.UUID:
    try:
        return uuid.UUID(request.state.user_id)
    except (AttributeError, TypeError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        ) from error


@app.get('/chat')
def chat(request: Request):
    authenticated_user_id(request)
    return templates.TemplateResponse(
        request=request,
        name="chat.html",
        context={},
    )


@app.post("/logout")
def logout():
    response = RedirectResponse(
        url="/login",
        status_code=status.HTTP_303_SEE_OTHER,
    )
    response.delete_cookie(
        key=JWT_COOKIE_NAME,
        path="/",
        httponly=True,
        secure=JWT_COOKIE_SECURE,
        samesite="lax",
    )
    return response


def repository_response(
    repository: Repository,
    conversation: Conversation | None = None,
) -> RepositoryResponse:
    conversation_id = (
        conversation.id
        if conversation is not None
        else repository.conversation.id
        if repository.conversation
        else None
    )
    return RepositoryResponse(
        id=repository.id,
        repo_url=repository.repo_url,
        owner=repository.owner,
        name=repository.name,
        description=repository.description,
        default_branch=repository.default_branch,
        status=repository.status,
        total_files=repository.total_files,
        total_chunks=repository.total_chunks,
        conversation_id=conversation_id,
        created_at=repository.created_at,
        indexed_at=repository.indexed_at,
    )


@app.post('/register',response_model=Register_Response)
async def register_user(
    user: Register_User,
    db: Annotated[AsyncSession, Depends(get_db)],
):

    if user.password!=user.confirm_password:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,detail="passwords donot match")

    hashed_password = await run_in_threadpool(hash_password, user.password)
    
    statement=select(User).where(User.email==user.email)

    email_check = (await db.execute(statement)).scalar_one_or_none()

    if email_check:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT,detail="email already exists")

    new_user=User(
        email=user.email,
        password_hash=hashed_password,
        )

    db.add(new_user)

    await db.commit()
    await db.refresh(new_user)

    return new_user
    

@app.post('/login')
async def login_user(
    user: Login,
    db: Annotated[AsyncSession, Depends(get_db)],
):

    email=user.email
    query=select(User).where(User.email==email)
    user_results = (await db.execute(query)).scalar_one_or_none()
    

    if not user_results:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail="Invalid email or password")
    
    password_verification = await run_in_threadpool(
        verify_password,
        user.password,
        user_results.password_hash,
    )
    
    if password_verification:
        token = jwt.encode(
            {
                "sub": str(user_results.id),
                "exp": datetime.now(timezone.utc) + JWT_LIFETIME,
            },
            JWT_SECRET_KEY,
            algorithm=JWT_ALGORITHM,
        )
        response = JSONResponse({"message": "Login successful."})
        response.set_cookie(
            key=JWT_COOKIE_NAME,
            value=token,
            httponly=True,
            secure=JWT_COOKIE_SECURE,
            samesite="lax",
            max_age=int(JWT_LIFETIME.total_seconds()),
            path="/",
        )
        return response

    else:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail="Invalid email or password")



@app.get("/repositories", response_model=list[RepositoryResponse])
async def list_repositories(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    user_id = authenticated_user_id(request)
    repositories = (await db.execute(
        select(Repository)
        .options(selectinload(Repository.conversation))
        .where(Repository.user_id == user_id)
        .order_by(Repository.created_at.desc())
    )).scalars().all()
    return [repository_response(repository) for repository in repositories]


@app.post(
    "/repo_ingest",
    response_model=RepositoryIngestionResponse,
)
async def ingest_repo(
    repo: Project,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    from backend.api.services.repository_chat import (
        collection_name_for_repository,
        ingest_repository_content,
    )

    user_id = authenticated_user_id(request)
    url = str(repo.repo_url).rstrip("/")
    path_parts = urlsplit(url).path.strip("/").split("/")
    owner = path_parts[0]
    name = path_parts[1].removesuffix(".git")

    repository = (await db.execute(
        select(Repository).where(
            Repository.user_id == user_id,
            func.lower(Repository.owner) == owner.lower(),
            func.lower(Repository.name) == name.lower(),
        )
    )).scalar_one_or_none()
    if repository is not None and repository.status == "processing":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This repository is already being ingested.",
        )

    if repository is None:
        repository = Repository(
            user_id=user_id,
            repo_url=url,
            owner=owner,
            name=name,
        )
        db.add(repository)
        await db.flush()
    else:
        repository.status = "processing"
        repository.error_message = None

    repository.status = "processing"
    ingestion_job = IngestionJob(
        repository_id=repository.id,
        status="processing",
        started_at=datetime.now(timezone.utc),
    )
    db.add(ingestion_job)
    await db.commit()

    repository_id = repository.id
    ingestion_job_id = ingestion_job.id
    collection_name = collection_name_for_repository(repository.id)
    try:
        repository_data, total_chunks = await ingest_repository_content(
            url,
            collection_name,
        )
    except Exception as error:
        await db.rollback()
        repository = await db.get(Repository, repository_id)
        ingestion_job = await db.get(IngestionJob, ingestion_job_id)
        repository.status = "failed"
        repository.error_message = str(error)
        ingestion_job.status = "failed"
        ingestion_job.error_message = str(error)
        ingestion_job.completed_at = datetime.now(timezone.utc)
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Repository ingestion failed: {error}",
        ) from error

    metadata = repository_data["metadata"]
    repository.repo_url = metadata["html_url"]
    repository.owner = metadata["owner"]
    repository.name = metadata["name"]
    repository.description = metadata.get("description")
    repository.github_metadata = metadata["github_metadata"]
    repository.language = metadata.get("language")
    repository.stargazers_count = metadata.get("stars", 0)
    repository.size_kb = metadata.get("size_kb", 0)
    updated_at = metadata.get("updated_at")
    repository.github_updated_at = (
        datetime.fromisoformat(updated_at.replace("Z", "+00:00"))
        if updated_at
        else None
    )
    repository.default_branch = metadata["default_branch"]
    repository.commit_sha = metadata.get("commit_sha")
    repository.status = "ready"
    repository.total_files = repository_data["downloaded_files"]
    repository.total_chunks = total_chunks
    repository.error_message = None
    repository.indexed_at = datetime.now(timezone.utc)

    ingestion_job.status = "completed"
    ingestion_job.total_files = repository_data["selected_files"]
    ingestion_job.processed_files = repository_data["selected_files"]
    ingestion_job.total_chunks = total_chunks
    ingestion_job.completed_at = datetime.now(timezone.utc)

    conversation = (await db.execute(
        select(Conversation).where(
            Conversation.repository_id == repository.id
        )
    )).scalar_one_or_none()
    if conversation is None:
        conversation = Conversation(
            user_id=user_id,
            repository_id=repository.id,
            title=f"Chat with {repository.owner}/{repository.name}",
        )
        db.add(conversation)

    await db.commit()
    await db.refresh(repository)
    await db.refresh(ingestion_job)
    await db.refresh(conversation)

    return RepositoryIngestionResponse(
        repository=repository_response(repository, conversation),
        ingestion_id=ingestion_job.id,
        message=(
            "Ingestion completed. You can now ask questions about this repository."
        ),
    )


@app.get(
    "/repositories/{repository_id}/messages",
    response_model=ConversationMessagesResponse,
)
async def get_repository_messages(
    repository_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    user_id = authenticated_user_id(request)
    repository = (await db.execute(
        select(Repository)
        .options(selectinload(Repository.conversation))
        .where(
            Repository.id == repository_id,
            Repository.user_id == user_id,
        )
    )).scalar_one_or_none()
    if repository is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found.",
        )
    if repository.status != "ready" or repository.conversation is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Repository ingestion has not completed.",
        )

    messages = (await db.execute(
        select(Message)
        .where(Message.conversation_id == repository.conversation.id)
        .order_by(Message.created_at)
    )).scalars().all()
    return ConversationMessagesResponse(
        conversation_id=repository.conversation.id,
        messages=messages,
    )


@app.delete("/repositories/{repository_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_repository(
    repository_id: uuid.UUID,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    from backend.api.services.repository_chat import delete_repository_index

    user_id = authenticated_user_id(request)
    repository = (await db.execute(
        select(Repository).where(
            Repository.id == repository_id,
            Repository.user_id == user_id,
        )
    )).scalar_one_or_none()
    if repository is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found.",
        )
    if repository.status == "processing":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete a repository while ingestion is in progress.",
        )

    try:
        await delete_repository_index(repository.id)
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Could not delete the repository index: {error}",
        ) from error
    await db.delete(repository)
    await db.commit()


@app.post(
    "/repositories/{repository_id}/questions",
    response_model=QuestionResponse,
)
async def ask_repository_question(
    repository_id: uuid.UUID,
    question: AskQuestion,
    request: Request,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    from backend.api.services.repository_chat import (
        answer_repository_question,
    )

    user_id = authenticated_user_id(request)
    prompt = question.question.strip()
    if not prompt:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Question cannot be blank.",
        )

    repository = (await db.execute(
        select(Repository)
        .options(selectinload(Repository.conversation))
        .where(
            Repository.id == repository_id,
            Repository.user_id == user_id,
        )
    )).scalar_one_or_none()
    if repository is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Repository not found.",
        )
    if repository.status != "ready" or repository.conversation is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Repository ingestion has not completed.",
        )

    conversation_id = repository.conversation.id
    await db.rollback()

    try:
        answer = await answer_repository_question(repository_id, prompt)
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Could not answer the question: {error}",
        ) from error

    message_time = datetime.now(timezone.utc)
    user_message = Message(
        conversation_id=conversation_id,
        role="user",
        content=prompt,
        sources=[],
        created_at=message_time,
    )
    assistant_message = Message(
        conversation_id=conversation_id,
        role="assistant",
        content=answer["answer"],
        sources=answer.get("sources", []),
        created_at=message_time + timedelta(microseconds=1),
    )
    conversation = (await db.execute(
        select(Conversation).where(Conversation.id == conversation_id)
    )).scalar_one()
    conversation.updated_at = datetime.now(timezone.utc)
    db.add_all([user_message, assistant_message])
    await db.commit()
    await db.refresh(user_message)
    await db.refresh(assistant_message)

    return QuestionResponse(
        user_message=user_message,
        assistant_message=assistant_message,
    )
    