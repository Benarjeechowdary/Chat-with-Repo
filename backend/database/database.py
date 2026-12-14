
import os

from dotenv import load_dotenv

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from backend.src.github_rag.utils.project_paths import CONFIG_ENV_PATH

load_dotenv(CONFIG_ENV_PATH)

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL is missing from environment variables")


# Database connection
engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    echo=False
)


# Database session factory
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)


# Base class for database models
Base = declarative_base()


# Database session dependency for future FastAPI endpoints
def get_db():

    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()
