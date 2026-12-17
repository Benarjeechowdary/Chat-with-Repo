from __future__ import annotations

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from backend.api import models
from backend.api.auth import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    create_access_token,
    decode_access_token,
)
from backend.api.database import get_db
from backend.api.password_hash import hash_password, verify_password
from backend.api.schemas import (
    LoginResponse,
    LoginUser,
    RepositoryResponse,
    UserCreate,
    UserResponse,
)

router = APIRouter()

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)


def _parse_uuid(value: str, label: str = "identifier") -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {label} format",
        ) from exc


async def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> models.User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired access token",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized

    try:
        raw_user_id = decode_access_token(credentials.credentials)
        user_uuid = uuid.UUID(str(raw_user_id))
    except (InvalidTokenError, ValueError, TypeError):
        raise unauthorized

    user = (
        await db.execute(select(models.User).where(models.User.id == user_uuid))
    ).scalars().first()

    if user is None:
        raise unauthorized

    return user


def require_path_user(user_id: str, current_user: models.User) -> uuid.UUID:
    path_user_uuid = _parse_uuid(user_id, "user_id")
    if path_user_uuid != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return path_user_uuid


# REGISTER USER
@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_user(
    user: UserCreate,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(models.User).where(models.User.email == user.email)
    )
    existing_user = result.scalars().first()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already exists",
        )

    hashed_password = await run_in_threadpool(hash_password, user.password)

    new_user = models.User(
        email=user.email,
        password_hash=hashed_password,
    )

    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)

    return new_user


# LOGIN USER
@router.post("/login", response_model=LoginResponse)
async def login_user(
    user: LoginUser,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    result = await db.execute(
        select(models.User).where(models.User.email == user.email)
    )
    existing_user = result.scalars().first()

    if not existing_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    verify_pass = await run_in_threadpool(
        verify_password,
        existing_user.password_hash,
        user.password,
    )

    if not verify_pass:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    return {
        "id": existing_user.id,
        "email": existing_user.email,
        "access_token": create_access_token(str(existing_user.id)),
        "token_type": "bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    }


# GET PARTICULAR USER DETAILS
@router.get("/users/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: str,
    current_user: Annotated[models.User, Depends(get_current_user)],
):
    require_path_user(user_id, current_user)
    return current_user


# DELETE USER
@router.delete(
    "/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_user(
    user_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[models.User, Depends(get_current_user)],
):
    require_path_user(user_id, current_user)

    await db.delete(current_user)
    await db.commit()


# GET ALL REPOSITORIES OF A USER
@router.get(
    "/users/{user_id}/repos",
    response_model=list[RepositoryResponse],
)
async def get_user_repositories(
    user_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[models.User, Depends(get_current_user)],
):
    require_path_user(user_id, current_user)

    result = await db.execute(
        select(models.Repository)
        .where(models.Repository.user_id == current_user.id)
        .order_by(models.Repository.created_at.desc())
    )
    repositories = result.scalars().all()

    return repositories