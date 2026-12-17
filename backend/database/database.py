
import os
from collections.abc import AsyncIterator

from dotenv import load_dotenv

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import declarative_base

from backend.src.github_rag.utils.project_paths import CONFIG_ENV_PATH

load_dotenv(CONFIG_ENV_PATH)

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL is missing from environment variables")

database_url = make_url(DATABASE_URL)
if database_url.drivername in {"postgres", "postgresql"}:
    database_url = database_url.set(drivername="postgresql+psycopg")
elif database_url.drivername == "postgresql+psycopg2":
    database_url = database_url.set(drivername="postgresql+psycopg")
elif database_url.drivername != "postgresql+psycopg":
    raise ValueError(
        "DATABASE_URL must use PostgreSQL with the psycopg driver"
    )

engine = create_async_engine(
    database_url,
    pool_pre_ping=True,
    echo=False
)

SessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    autoflush=False,
    expire_on_commit=False,
)


Base = declarative_base()


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as db:
        yield db
