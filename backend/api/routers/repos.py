
import logging
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError
from sqlalchemy import select, insert
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from backend.api import models
from backend.api.auth import decode_access_token
from backend.api.database import get_db
from backend.api.schemas import (
    RepositoryRequest,
    RepositoryResponse,
    ChatTurnResponse,
    ConversationResponse,
    MessageCreate,
    MessageResponse
)
from backend.src.github_rag.ingestion.github_repo_ingestion import ingest_repository
from backend.src.github_rag.ingestion.document_processing import (
    chunk_documents,
    create_documents
)
from backend.src.github_rag.vectorstore.vector_store import (
    delete_repository_chunks,
    store_repository_chunks
)
from backend.src.github_rag.retrieval.hybrid_retrieval import (
    get_hybrid_retriever
)
from backend.src.github_rag.generation.rag_chain import answer_question


router=APIRouter()

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme)
    ],
    db: Annotated[AsyncSession, Depends(get_db)]
) -> models.User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired access token",
        headers={"WWW-Authenticate": "Bearer"}
    )

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized

    try:
        user_id = decode_access_token(credentials.credentials)
    except InvalidTokenError:
        raise unauthorized

    user = (await db.execute(
        select(models.User).where(models.User.id == user_id)
    )).scalars().first()

    if user is None:
        raise unauthorized

    return user


def require_path_user(user_id: str, current_user: models.User) -> None:
    if user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

@router.post(
    "/users/{user_id}/repo_ingest",
    response_model=RepositoryResponse,
    status_code=status.HTTP_201_CREATED
)
async def repo_ingestion(
    user_id: str,
    repo: RepositoryRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[models.User, Depends(get_current_user)]
):

    require_path_user(user_id, current_user)
    user_id = current_user.id

    repo_id = None
    vector_write_attempted = False
    db_committed = False

    async def cleanup_failed_ingestion():
        if repo_id is None or not vector_write_attempted or db_committed:
            return True

        try:
            await delete_repository_chunks(user_id, repo_id)
        except Exception:
            logger.exception(
                "Failed to clean up vectors for user %s, repository %s",
                user_id,
                repo_id
            )
            return False

        return True

    # 2. Run repository ingestion
    try:
        result = await ingest_repository(str(repo.repo_url))

        if not result or not result.get("metadata"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Repository ingestion failed"
            )

        metadata = result["metadata"]

        # 3. Insert repository metadata into database
        stmt = insert(models.Repository).values(
            owner=metadata["owner"],
            repo=metadata["name"],
            description=metadata.get("description"),
            branch=metadata["default_branch"],
            language=metadata.get("language"),
            repo_size=metadata["size_kb"],
            repo_url=metadata["html_url"],
            user_id=user_id
        ).returning(models.Repository)

        inserted_result = await db.execute(stmt)

        new_repository = inserted_result.scalar_one()

        repo_id = new_repository.repo_id
        conversation = models.Conversation(
            user_id=user_id,
            repo_id=repo_id
        )
        new_repository.conversation = conversation
        db.add(conversation)
        await db.flush()

        # Process repository documents
        documents = await run_in_threadpool(
            create_documents,
            result,
            user_id,
            repo_id
        )

        chunks = await run_in_threadpool(chunk_documents, documents)

        # Store chunks in ChromaDB
        vector_write_attempted = True
        storage_result = await store_repository_chunks(chunks)

        print("STORAGE RESULT:", storage_result)

        # Commit only after the vectors have been written.
        await db.commit()
        db_committed = True

        await db.refresh(new_repository)

        return new_repository

    except IntegrityError:
        await db.rollback()
        cleanup_succeeded = await cleanup_failed_ingestion()

        if not cleanup_succeeded:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=(
                    "Repository already exists, but failed to clean up "
                    "its vectors"
                )
            )

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This repository already exists in your account"
        )

    except HTTPException as e:
        await db.rollback()
        if not await cleanup_failed_ingestion():
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=(
                    "Repository ingestion failed and vector cleanup also "
                    "failed; manual cleanup may be required"
                )
            ) from e
        raise

    except Exception as e:
        await db.rollback()
        cleanup_succeeded = await cleanup_failed_ingestion()

        if not cleanup_succeeded:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=(
                    "Repository ingestion failed and vector cleanup also "
                    "failed; manual cleanup may be required"
                )
            ) from e

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Repository ingestion failed: {str(e)}"
        )

@router.get(
    "/users/{user_id}/repositories/{repo_id}/conversation",
    response_model=ConversationResponse
)
async def get_repository_conversation(
    user_id: str,
    repo_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[models.User, Depends(get_current_user)]
):
    require_path_user(user_id, current_user)

    conversation = (await db.execute(
        select(models.Conversation)
        .join(
            models.Repository,
            models.Repository.repo_id == models.Conversation.repo_id
        )
        .where(
            models.Repository.repo_id == repo_id,
            models.Repository.user_id == current_user.id,
            models.Conversation.repo_id == repo_id,
            models.Conversation.user_id == current_user.id
        )
    )).scalars().first()

    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation


@router.get(
    "/users/{user_id}/repositories/{repo_id}/conversation/"
    "{conversation_id}/messages",
    response_model=list[MessageResponse]
)
async def list_conversation_messages(
    user_id: str,
    repo_id: str,
    conversation_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[models.User, Depends(get_current_user)]
):
    require_path_user(user_id, current_user)

    conversation = (await db.execute(
        select(models.Conversation).where(
            models.Conversation.conversation_id == conversation_id,
            models.Conversation.user_id == current_user.id,
            models.Conversation.repo_id == repo_id
        )
    )).scalars().first()

    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    result = await db.execute(
        select(models.Message)
        .where(models.Message.conversation_id == conversation_id)
        .order_by(models.Message.order_index.asc())
    )
    return result.scalars().all()


@router.post(
    "/users/{user_id}/repositories/{repo_id}/conversation/"
    "{conversation_id}/messages",
    response_model=ChatTurnResponse
)
async def add_conversation_message(
    user_id: str,
    repo_id: str,
    conversation_id: str,
    request: MessageCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[models.User, Depends(get_current_user)]
):
    require_path_user(user_id, current_user)

    conversation = (await db.execute(
        select(models.Conversation).where(
            models.Conversation.conversation_id == conversation_id,
            models.Conversation.user_id == current_user.id,
            models.Conversation.repo_id == repo_id
        )
    )).scalars().first()

    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")

    history_result = await db.execute(
        select(models.Message)
        .where(models.Message.conversation_id == conversation_id)
        .order_by(models.Message.order_index.asc())
    )
    previous_messages = history_result.scalars().all()
    next_order_index = len(previous_messages) + 1
    recent_history = [
        {"role": message.role, "content": message.content}
        for message in previous_messages[-12:]
    ]

    try:
        retriever = await get_hybrid_retriever(current_user.id, repo_id)
        answer_result = await answer_question(
            query=request.content,
            retriever=retriever,
            history=recent_history
        )
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except Exception as error:
        logger.exception("Failed to answer conversation message")
        raise HTTPException(
            status_code=500,
            detail="Unable to generate a response"
        ) from error

    if isinstance(answer_result, dict):
        answer_text = str(answer_result.get("answer", ""))
        sources = answer_result.get("sources", [])
    else:
        answer_text = str(answer_result)
        sources = []

    if not answer_text:
        raise HTTPException(
            status_code=500,
            detail="The assistant returned an empty response"
        )

    user_message = models.Message(
        conversation_id=conversation_id,
        order_index=next_order_index,
        role="user",
        content=request.content
    )
    assistant_message = models.Message(
        conversation_id=conversation_id,
        order_index=next_order_index + 1,
        role="assistant",
        content=answer_text,
        sources=sources
    )

    conversation.updated_at = datetime.now(ZoneInfo("Asia/Kolkata"))

    db.add_all([user_message, assistant_message])
    await db.commit()
    await db.refresh(user_message)
    await db.refresh(assistant_message)

    return {
        "conversation_id": conversation_id,
        "user_message": user_message,
        "assistant_message": assistant_message
    }
