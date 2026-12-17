from __future__ import annotations

from sqlalchemy.orm import mapped_column,Mapped,relationship
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Index,
    JSON,
    String,
    UniqueConstraint
)
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo
from typing import Any
from backend.api.database import Base

class User(Base):
    __tablename__="users"
    id:Mapped[str]=mapped_column(String,primary_key=True,default=lambda : str(uuid.uuid4()))
    email:Mapped[str]=mapped_column(String,nullable=False,unique=True,index=True)
    password:Mapped[str]=mapped_column(String,nullable=False)
    created_at:Mapped[datetime]=mapped_column(DateTime(timezone=True),
                                              default=lambda: datetime.now(ZoneInfo("Asia/Kolkata")),
    nullable=False)

    repos:Mapped[list[Repository]]=relationship(back_populates="main_user",
                                                 cascade="all, delete-orphan")
    conversations: Mapped[list[Conversation]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan"
    )


class Repository(Base):
    __tablename__="repositories"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "owner",
            "repo",
            name="unique_user_repository"
        ),
    )

    repo_id:Mapped[str]=mapped_column(String,primary_key=True,default=lambda: str(uuid.uuid4()))
    owner:Mapped[str]=mapped_column(String,nullable=False)
    repo:Mapped[str]=mapped_column(String,nullable=False)
    description:Mapped[str | None]=mapped_column(String)
    branch:Mapped[str]=mapped_column(String,nullable=False)
    repo_size:Mapped[int]=mapped_column(Integer,nullable=False)
    language:Mapped[str | None]=mapped_column(String,default=None)
    repo_url:Mapped[str]=mapped_column(String,nullable=False)
    user_id:Mapped[str]=mapped_column(ForeignKey('users.id'),index=True,nullable=False)
    date_posted:Mapped[datetime]=mapped_column(DateTime(timezone=True),nullable=False,
                                               default=lambda :datetime.now(ZoneInfo("Asia/Kolkata")))

    main_user:Mapped[User]=relationship(back_populates="repos")
    conversation: Mapped[Conversation | None] = relationship(
        back_populates="repository",
        cascade="all, delete-orphan",
        uselist=False,
        lazy="raise"
    )

    @property
    def conversation_id(self) -> str | None:
        if self.conversation is None:
            return None
        return self.conversation.conversation_id


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        Index(
            "uq_conversations_repo_id",
            "repo_id",
            unique=True
        ),
    )

    conversation_id: Mapped[str] = mapped_column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    repo_id: Mapped[str] = mapped_column(
        ForeignKey("repositories.repo_id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(ZoneInfo("Asia/Kolkata")),
        nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(ZoneInfo("Asia/Kolkata")),
        onupdate=lambda: datetime.now(ZoneInfo("Asia/Kolkata")),
        nullable=False
    )

    user: Mapped[User] = relationship(back_populates="conversations")
    repository: Mapped[Repository] = relationship(
        back_populates="conversation"
    )
    messages: Mapped[list[Message]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.order_index"
    )


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint(
            "role IN ('user', 'assistant')",
            name="check_message_role"
        ),
    )

    message_id: Mapped[str] = mapped_column(
        String,
        primary_key=True,
        default=lambda: str(uuid.uuid4())
    )
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.conversation_id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(String, nullable=False)
    sources: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSON,
        nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(ZoneInfo("Asia/Kolkata")),
        nullable=False
    )

    conversation: Mapped[Conversation] = relationship(
        back_populates="messages"
    )
