from __future__ import annotations

import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import delete, select

from backend.api import models
from backend.api.database import Base, SessionLocal, engine
from backend.api.routers import repos, users


async def ensure_one_conversation_per_repository(
    session_factory=SessionLocal,
) -> None:
    async with session_factory() as db:
        repositories = (
            await db.execute(select(models.Repository))
        ).scalars().all()

        conversations = (
            await db.execute(
                select(models.Conversation).order_by(
                    models.Conversation.repository_id,
                    models.Conversation.created_at,
                    models.Conversation.id,
                )
            )
        ).scalars().all()

        conversations_by_repo: dict[uuid.UUID, list[models.Conversation]] = {}
        for conversation in conversations:
            conversations_by_repo.setdefault(
                conversation.repository_id,
                [],
            ).append(conversation)

        for repository in repositories:
            repo_conversations = conversations_by_repo.get(repository.id, [])

            if not repo_conversations:
                db.add(
                    models.Conversation(
                        user_id=repository.user_id,
                        repository_id=repository.id,
                        title=f"{repository.owner}/{repository.name}",
                    )
                )
                continue

            canonical = repo_conversations[0]
            canonical.user_id = repository.user_id
            if not canonical.title:
                canonical.title = f"{repository.owner}/{repository.name}"

            if len(repo_conversations) == 1:
                continue

            conversation_ids = [conv.id for conv in repo_conversations]
            messages = (
                await db.execute(
                    select(models.Message)
                    .join(
                        models.Conversation,
                        models.Conversation.id == models.Message.conversation_id,
                    )
                    .where(models.Message.conversation_id.in_(conversation_ids))
                    .order_by(
                        models.Conversation.created_at,
                        models.Conversation.id,
                        models.Message.created_at,
                        models.Message.id,
                    )
                )
            ).scalars().all()

            for message in messages:
                message.conversation_id = canonical.id

            duplicate_ids = conversation_ids[1:]
            await db.flush()
            await db.execute(
                delete(models.Conversation).where(
                    models.Conversation.id.in_(duplicate_ids)
                )
            )

        await db.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    await ensure_one_conversation_per_repository()
    yield


app = FastAPI(lifespan=lifespan)

app.include_router(users.router, tags=["users"])
app.include_router(repos.router, tags=["repos"])


@app.get("/")
async def home():
    return {"message": "hello"}