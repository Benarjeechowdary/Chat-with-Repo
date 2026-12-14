from backend.database.database import SessionLocal

from backend.database.models import (
    User,
    Repository,
    Conversation,
    Message,
    IngestionJob
)


def test_database():

    db = SessionLocal()

    try:

        # 1. Create user
        user = User(
            email="test@example.com",
            password_hash="temporary_test_hash"
        )

        db.add(user)
        db.flush()

        # 2. Create repository
        repository = Repository(
            user_id=user.id,
            repo_url="https://github.com/user/test-repo",
            owner="user",
            name="test-repo",
            status="pending"
        )

        db.add(repository)
        db.flush()

        # 3. Create conversation
        conversation = Conversation(
            user_id=user.id,
            repository_id=repository.id,
            title="Test Repository Chat"
        )

        db.add(conversation)
        db.flush()

        # 4. Create ingestion job
        job = IngestionJob(
            repository_id=repository.id,
            status="pending"
        )

        db.add(job)

        # 5. Create messages
        message = Message(
            conversation_id=conversation.id,
            role="user",
            content="How does this repository work?"
        )

        db.add(message)

        db.commit()

        print("\nDatabase test successful!")

        print("User ID:", user.id)
        print("Repository ID:", repository.id)
        print("Conversation ID:", conversation.id)

        # 6. Retrieve conversation
        saved_conversation = db.query(Conversation).filter(
            Conversation.id == conversation.id
        ).first()

        print("\nConversation:", saved_conversation.title)

        print("\nMessages:")

        for msg in saved_conversation.messages:
            print(msg.role, ":", msg.content)

    except Exception as e:

        db.rollback()
        print("Database error:", e)

    finally:
        db.close()


if __name__ == "__main__":
    test_database()