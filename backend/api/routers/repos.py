from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from backend.api import models
from backend.api.auth import decode_access_token
from backend.api.database import get_db
from backend.api.schemas import (
    ChatTurnResponse,
    ConversationResponse,
    MessageCreate,
    MessageResponse,
    RepositoryRequest,
    RepositoryResponse,
)
from backend.src.github_rag.generation.rag_chain import answer_question
from backend.src.github_rag.ingestion.document_processing import (
    chunk_documents,
    create_documents,
)
from backend.src.github_rag.ingestion.github_repo_ingestion import ingest_repository
from backend.src.github_rag.retrieval.hybrid_retrieval import get_hybrid_retriever
from backend.src.github_rag.vectorstore.vector_store import (
    delete_repository_chunks,
    store_repository_chunks,
)

router = APIRouter()

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)


def _parse_uuid(value: str, label: str = "identifier") -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label} format",
        ) from exc


async def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> models.User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired access token",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized

    try:
        raw_user_id = decode_access_token(credentials.credentials)
        user_uuid = uuid.UUID(str(raw_user_id))
    except (InvalidTokenError, ValueError, TypeError):
        raise unauthorized

    user = (
        await db.execute(select(models.User).where(models.User.id == user_uuid))
    ).scalars().first()

    if user is None:
        raise unauthorized

    return user


def require_path_user(user_id: str, current_user: models.User) -> uuid.UUID:
    path_user_uuid = _parse_uuid(user_id, "user_id")
    if path_user_uuid != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return path_user_uuid


@router.post(
    "/users/{user_id}/repo_ingest",
    response_model=RepositoryResponse,
    status_code=status.HTTP_201_CREATED,
)
async def repo_ingestion(
    user_id: str,
    repo: RepositoryRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[models.User, Depends(get_current_user)],
):
    require_path_user(user_id, current_user)
    user_uuid = current_user.id

    repo_uuid: uuid.UUID | None = None
    vector_write_attempted = False
    db_committed = False

    async def cleanup_failed_ingestion() -> bool:
        if repo_uuid is None or not vector_write_attempted or db_committed:
            return True

        try:
            await delete_repository_chunks(str(user_uuid), str(repo_uuid))
        except Exception:
            logger.exception(
                "Failed to clean up vectors for user %s, repository %s",
                user_uuid,
                repo_uuid,
            )
            return False

        return True

    try:
        result = await ingest_repository(str(repo.repo_url))

        if not result or not result.get("metadata"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Repository ingestion failed",
            )

        metadata = result["metadata"]
        owner = metadata["owner"]
        repo_name = metadata["name"]
        now_utc = datetime.now(timezone.utc)

        new_repository = models.Repository(
            user_id=user_uuid,
            repo_url=metadata.get("html_url") or str(repo.repo_url),
            owner=owner,
            name=repo_name,
            description=metadata.get("description"),
            github_metadata=metadata,
            language=metadata.get("language"),
            stargazers_count=metadata.get("stars", 0),
            size_kb=metadata.get("size_kb", 0),
            github_updated_at=metadata.get("updated_at"),
            default_branch=metadata.get("default_branch"),
            commit_sha=result.get("commit_sha") or metadata.get("commit_sha"),
            status="processing",
        )
        db.add(new_repository)
        await db.flush()

        repo_uuid = new_repository.id

        ingestion_job = models.IngestionJob(
            repository_id=repo_uuid,
            status="processing",
            started_at=now_utc,
        )
        conversation = models.Conversation(
            user_id=user_uuid,
            repository_id=repo_uuid,
            title=f"{owner}/{repo_name}",
        )
        db.add_all([ingestion_job, conversation])
        await db.flush()

        documents = await run_in_threadpool(
            create_documents,
            result,
            str(user_uuid),
            str(repo_uuid),
        )
        ingestion_job.total_files = len(documents)
        ingestion_job.processed_files = len(documents)

        chunks = await run_in_threadpool(chunk_documents, documents)

        vector_write_attempted = True
        storage_result = await store_repository_chunks(chunks)
        print("STORAGE RESULT:", storage_result)

        completed_at = datetime.now(timezone.utc)
        ingestion_job.status = "completed"
        ingestion_job.completed_at = completed_at

        new_repository.status = "ready"
        new_repository.total_chunks = len(chunks)
        new_repository.indexed_at = completed_at
        new_repository.error_message = None

        await db.commit()
        db_committed = True
        await db.refresh(new_repository)

        return new_repository

    except IntegrityError as exc:
        await db.rollback()
        cleanup_succeeded = await cleanup_failed_ingestion()

        if not cleanup_succeeded:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=(
                    "Repository already exists, but failed to clean up "
                    "its vectors"
                ),
            ) from exc

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This repository already exists in your account",
        ) from exc

    except HTTPException as exc:
        await db.rollback()
        if not await cleanup_failed_ingestion():
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=(
                    "Repository ingestion failed and vector cleanup also "
                    "failed; manual cleanup may be required"
                ),
            ) from exc
        raise

    except Exception as exc:
        await db.rollback()
        cleanup_succeeded = await cleanup_failed_ingestion()

        if not cleanup_succeeded:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=(
                    "Repository ingestion failed and vector cleanup also "
                    "failed; manual cleanup may be required"
                ),
            ) from exc

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Repository ingestion failed: {str(exc)}",
        ) from exc


@router.get(
    "/users/{user_id}/repositories/{repo_id}/conversation",
    response_model=ConversationResponse,
)
async def get_repository_conversation(
    user_id: str,
    repo_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[models.User, Depends(get_current_user)],
):
    require_path_user(user_id, current_user)
    repo_uuid = _parse_uuid(repo_id, "repo_id")

    conversation = (
        await db.execute(
            select(models.Conversation)
            .join(
                models.Repository,
                models.Repository.id == models.Conversation.repository_id,
            )
            .where(
                models.Repository.id == repo_uuid,
                models.Repository.user_id == current_user.id,
                models.Conversation.repository_id == repo_uuid,
                models.Conversation.user_id == current_user.id,
            )
        )
    ).scalars().first()

    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    return conversation


@router.get(
    "/users/{user_id}/repositories/{repo_id}/conversation/"
    "{conversation_id}/messages",
    response_model=list[MessageResponse],
)
async def list_conversation_messages(
    user_id: str,
    repo_id: str,
    conversation_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[models.User, Depends(get_current_user)],
):
    require_path_user(user_id, current_user)
    repo_uuid = _parse_uuid(repo_id, "repo_id")
    conversation_uuid = _parse_uuid(conversation_id, "conversation_id")

    conversation = (
        await db.execute(
            select(models.Conversation).where(
                models.Conversation.id == conversation_uuid,
                models.Conversation.user_id == current_user.id,
                models.Conversation.repository_id == repo_uuid,
            )
        )
    ).scalars().first()

    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    result = await db.execute(
        select(models.Message)
        .where(models.Message.conversation_id == conversation_uuid)
        .order_by(models.Message.created_at.asc())
    )
    return result.scalars().all()


@router.post(
    "/users/{user_id}/repositories/{repo_id}/conversation/"
    "{conversation_id}/messages",
    response_model=ChatTurnResponse,
)
async def add_conversation_message(
    user_id: str,
    repo_id: str,
    conversation_id: str,
    request: MessageCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[models.User, Depends(get_current_user)],
):
    require_path_user(user_id, current_user)
    repo_uuid = _parse_uuid(repo_id, "repo_id")
    conversation_uuid = _parse_uuid(conversation_id, "conversation_id")

    conversation = (
        await db.execute(
            select(models.Conversation).where(
                models.Conversation.id == conversation_uuid,
                models.Conversation.user_id == current_user.id,
                models.Conversation.repository_id == repo_uuid,
            )
        )
    ).scalars().first()

    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    history_result = await db.execute(
        select(models.Message)
        .where(models.Message.conversation_id == conversation_uuid)
        .order_by(models.Message.created_at.asc())
    )
    previous_messages = history_result.scalars().all()
    recent_history = [
        {"role": message.role, "content": message.content}
        for message in previous_messages[-12:]
    ]

    try:
        retriever = await get_hybrid_retriever(
            str(current_user.id),
            str(repo_uuid),
        )
        answer_result = await answer_question(
            query=request.content,
            retriever=retriever,
            history=recent_history,
        )
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except Exception as error:
        logger.exception("Failed to answer conversation message")
        raise HTTPException(
            status_code=500,
            detail="Unable to generate a response",
        ) from error

    if isinstance(answer_result, dict):
        answer_text = str(answer_result.get("answer", ""))
        sources = answer_result.get("sources")
    else:
        answer_text = str(answer_result)
        sources = None

    if not answer_text:
        raise HTTPException(
            status_code=500,
            detail="The assistant returned an empty response",
        )

    user_message = models.Message(
        conversation_id=conversation_uuid,
        role="user",
        content=request.content,
    )
    assistant_message = models.Message(
        conversation_id=conversation_uuid,
        role="assistant",
        content=answer_text,
        sources=sources,
    )

    db.add_all([user_message, assistant_message])
    await db.commit()
    await db.refresh(user_message)
    await db.refresh(assistant_message)

    return {
        "conversation_id": conversation_uuid,
        "user_message": user_message,
        "assistant_message": assistant_message,
    }