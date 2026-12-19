import asyncio

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from backend.database.database import SessionLocal

from backend.database.models import (
    User,
    Repository,
    Conversation,
    Message,
    IngestionJob
)


async def test_database_async():
    async with SessionLocal() as db:
        try:
            # 1. Create user
            user = User(
                email="test@example.com",
                password_hash="temporary_test_hash",
            )

            db.add(user)
            await db.flush()

            # 2. Create repository
            repository = Repository(
                user_id=user.id,
                repo_url="https://github.com/user/test-repo",
                owner="user",
                name="test-repo",
                status="pending",
            )

            db.add(repository)
            await db.flush()

            # 3. Create conversation
            conversation = Conversation(
                user_id=user.id,
                repository_id=repository.id,
                title="Test Repository Chat",
            )

            db.add(conversation)
            await db.flush()

            # 4. Create ingestion job
            job = IngestionJob(
                repository_id=repository.id,
                status="pending",
            )

            db.add(job)

            # 5. Create messages
            message = Message(
                conversation_id=conversation.id,
                role="user",
                content="How does this repository work?",
            )

            db.add(message)

            await db.commit()

            print("\nDatabase test successful!")

            print("User ID:", user.id)
            print("Repository ID:", repository.id)
            print("Conversation ID:", conversation.id)

            # 6. Retrieve conversation
            saved_conversation = (await db.execute(
                select(Conversation)
                .options(selectinload(Conversation.messages))
                .where(
                    Conversation.id == conversation.id
                )
            )).scalar_one()

            print("\nConversation:", saved_conversation.title)

            print("\nMessages:")

            for msg in saved_conversation.messages:
                print(msg.role, ":", msg.content)

        except Exception as error:
            await db.rollback()
            print("Database error:", error)


def test_database():
    asyncio.run(test_database_async())


if __name__ == "__main__":
    test_database()