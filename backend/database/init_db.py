import asyncio

from sqlalchemy import text

from backend.database.database import (
    engine,
    Base
)

# Import all models so SQLAlchemy registers them
from backend.database.models import (
    User,
    Repository,
    Conversation,
    Message,
    IngestionJob
)


async def create_tables() -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(
            text(
                "ALTER TABLE repositories "
                "ADD COLUMN IF NOT EXISTS description TEXT"
            )
        )
        await connection.execute(
            text(
                "ALTER TABLE repositories "
                "ADD COLUMN IF NOT EXISTS github_metadata JSONB "
                "NOT NULL DEFAULT '{}'::jsonb"
            )
        )
        await connection.execute(
            text(
                "ALTER TABLE repositories "
                "ADD COLUMN IF NOT EXISTS language VARCHAR(100)"
            )
        )
        await connection.execute(
            text(
                "ALTER TABLE repositories "
                "ADD COLUMN IF NOT EXISTS stargazers_count INTEGER "
                "NOT NULL DEFAULT 0"
            )
        )
        await connection.execute(
            text(
                "ALTER TABLE repositories "
                "ADD COLUMN IF NOT EXISTS size_kb INTEGER NOT NULL DEFAULT 0"
            )
        )
        await connection.execute(
            text(
                "ALTER TABLE repositories "
                "ADD COLUMN IF NOT EXISTS github_updated_at TIMESTAMPTZ"
            )
        )

    print("Database connected successfully!")
    print("All tables created successfully!")


if __name__ == "__main__":
    asyncio.run(create_tables())