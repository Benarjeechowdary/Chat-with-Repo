
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import delete, select

from backend.api import models
from backend.api.database import Base, SessionLocal, engine
from backend.api.routers import users,repos


async def ensure_one_conversation_per_repository(
    session_factory=SessionLocal,
    database_engine=engine
) -> None:
    async with session_factory() as db:
        repositories = (await db.execute(
            select(models.Repository)
        )).scalars().all()
        conversations = (await db.execute(
            select(models.Conversation).order_by(
                models.Conversation.repo_id,
                models.Conversation.created_at,
                models.Conversation.conversation_id
            )
        )).scalars().all()

        conversations_by_repo: dict[str, list[models.Conversation]] = {}
        for conversation in conversations:
            conversations_by_repo.setdefault(
                conversation.repo_id,
                []
            ).append(conversation)

        for repository in repositories:
            repository_conversations = conversations_by_repo.get(
                repository.repo_id,
                []
            )

            if not repository_conversations:
                db.add(models.Conversation(
                    user_id=repository.user_id,
                    repo_id=repository.repo_id
                ))
                continue

            canonical = repository_conversations[0]
            canonical.user_id = repository.user_id

            if len(repository_conversations) == 1:
                continue

            conversation_ids = [
                conversation.conversation_id
                for conversation in repository_conversations
            ]
            messages = (await db.execute(
                select(models.Message)
                .join(
                    models.Conversation,
                    models.Conversation.conversation_id
                    == models.Message.conversation_id
                )
                .where(
                    models.Message.conversation_id.in_(conversation_ids)
                )
                .order_by(
                    models.Conversation.created_at,
                    models.Conversation.conversation_id,
                    models.Message.order_index,
                    models.Message.created_at,
                    models.Message.message_id
                )
            )).scalars().all()

            for index, message in enumerate(messages, start=1):
                message.order_index = -index

            await db.flush()

            for index, message in enumerate(messages, start=1):
                message.conversation_id = canonical.conversation_id
                message.order_index = index

            duplicate_ids = conversation_ids[1:]
            await db.flush()
            await db.execute(
                delete(models.Conversation).where(
                    models.Conversation.conversation_id.in_(duplicate_ids)
                )
            )

        await db.commit()

    unique_repo_index = next(
        index
        for index in models.Conversation.__table__.indexes
        if index.name == "uq_conversations_repo_id"
    )
    async with database_engine.begin() as connection:
        await connection.run_sync(
            lambda sync_connection: unique_repo_index.create(
                sync_connection,
                checkfirst=True
            )
        )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    await ensure_one_conversation_per_repository()
    yield


app = FastAPI(lifespan=lifespan)

app.include_router(users.router,tags=['users'])
app.include_router(repos.router,tags=['repos'])



@app.get("/")
async def home():
    return {"message": "hello"}









# INGEST GITHUB REPOSITORY
