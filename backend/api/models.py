from __future__ import annotations

import uuid

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from backend.api.database import Base

JSON_TYPE = JSON().with_variant(JSONB(), "postgresql")


# =====================================================
# 1. USERS
# =====================================================

class User(Base):
    __tablename__ = "users"

    id = Column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    email = Column(
        String(255),
        unique=True,
        nullable=False,
        index=True,
    )
    password_hash = Column(
        String(255),
        nullable=False,
    )
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    repositories = relationship(
        "Repository",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    conversations = relationship(
        "Conversation",
        back_populates="user",
        cascade="all, delete-orphan",
    )


# =====================================================
# 2. REPOSITORIES
# =====================================================

class Repository(Base):
    __tablename__ = "repositories"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "owner",
            "name",
            name="uq_user_owner_repo_name",
        ),
        CheckConstraint(
            "status IN ('pending', 'processing', 'ready', 'failed')",
            name="check_repository_status",
        ),
    )

    id = Column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id = Column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    repo_url = Column(
        Text,
        nullable=False,
    )
    owner = Column(
        String(255),
        nullable=False,
    )
    name = Column(
        String(255),
        nullable=False,
    )
    description = Column(Text)
    github_metadata = Column(
        JSON_TYPE,
        nullable=False,
        default=dict,
        server_default=text("'{}'"),
    )
    language = Column(String(100))
    stargazers_count = Column(
        Integer,
        default=0,
        nullable=False,
        server_default="0",
    )
    size_kb = Column(
        Integer,
        default=0,
        nullable=False,
        server_default="0",
    )
    github_updated_at = Column(DateTime(timezone=True))
    default_branch = Column(String(255))
    commit_sha = Column(String(100))

    # Current high-level ingestion state of the repository
    status = Column(
        String(30),
        default="pending",
        nullable=False,
        server_default=text("'pending'"),
    )
    total_chunks = Column(
        Integer,
        default=0,
        nullable=False,
        server_default="0",
    )
    error_message = Column(Text)
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    indexed_at = Column(DateTime(timezone=True))

    user = relationship(
        "User",
        back_populates="repositories",
    )
    conversation = relationship(
        "Conversation",
        back_populates="repository",
        uselist=False,
        cascade="all, delete-orphan",
    )
    ingestion_jobs = relationship(
        "IngestionJob",
        back_populates="repository",
        cascade="all, delete-orphan",
    )


# =====================================================
# 3. CONVERSATIONS
# =====================================================

class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    user_id = Column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    repository_id = Column(
        Uuid(as_uuid=True),
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    title = Column(
        String(255),
        nullable=False,
    )
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    user = relationship(
        "User",
        back_populates="conversations",
    )
    repository = relationship(
        "Repository",
        back_populates="conversation",
    )
    messages = relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at",
    )


# =====================================================
# 4. MESSAGES
# =====================================================

class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint(
            "role IN ('user', 'assistant')",
            name="check_message_role",
        ),
    )

    id = Column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    conversation_id = Column(
        Uuid(as_uuid=True),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role = Column(
        String(20),
        nullable=False,
    )
    content = Column(
        Text,
        nullable=False,
    )
    # Populated on assistant turns with retrieved file/chunk citations
    sources = Column(
        JSON_TYPE,
        nullable=True,
    )
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    conversation = relationship(
        "Conversation",
        back_populates="messages",
    )


# =====================================================
# 5. INGESTION JOBS
# =====================================================

class IngestionJob(Base):
    __tablename__ = "ingestion_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'processing', 'completed', 'failed')",
            name="check_ingestion_status",
        ),
    )

    id = Column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    repository_id = Column(
        Uuid(as_uuid=True),
        ForeignKey("repositories.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status = Column(
        String(30),
        default="pending",
        nullable=False,
        server_default=text("'pending'"),
    )
    total_files = Column(
        Integer,
        default=0,
        nullable=False,
        server_default="0",
    )
    processed_files = Column(
        Integer,
        default=0,
        nullable=False,
        server_default="0",
    )
    error_message = Column(Text)
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    repository = relationship(
        "Repository",
        back_populates="ingestion_jobs",
    )