
import logging
from fastapi import  status, Depends, HTTPException,APIRouter
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import InvalidTokenError
from typing import Annotated
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from starlette.concurrency import run_in_threadpool

from backend.api import models
from backend.api.auth import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    create_access_token,
    decode_access_token
)
from backend.api.database import  get_db
from backend.api.password_hash import hash_password, verify_password
from backend.api.schemas import (
    UserResponse,
    UserCreate,
    LoginUser,
    LoginResponse,
    RepositoryResponse
)

router=APIRouter()


logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme)
    ],
    db: Annotated[AsyncSession, Depends(get_db)]
) -> models.User:
    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired access token",
        headers={"WWW-Authenticate": "Bearer"}
    )

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise unauthorized

    try:
        user_id = decode_access_token(credentials.credentials)
    except InvalidTokenError:
        raise unauthorized

    user = (await db.execute(
        select(models.User).where(models.User.id == user_id)
    )).scalars().first()

    if user is None:
        raise unauthorized

    return user


def require_path_user(user_id: str, current_user: models.User) -> None:
    if user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )

# REGISTER USER
@router.post("/register", response_model=UserResponse)
async def create_user(
    user: UserCreate,
    db: Annotated[AsyncSession, Depends(get_db)]
):
    result = await db.execute(
        select(models.User).where(models.User.email == user.email)
    )

    existing_user = result.scalars().first()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already exists"
        )

    hashed_password = await run_in_threadpool(hash_password, user.password)

    new_user = models.User(
        email=user.email,
        password=hashed_password
    )

    db.add(new_user)
    await db.commit()
    await db.refresh(new_user)

    return new_user


# LOGIN USER
@router.post("/login", response_model=LoginResponse)
async def login_user(
    user: LoginUser,
    db: Annotated[AsyncSession, Depends(get_db)]
):
    result = await db.execute(
        select(models.User).where(models.User.email == user.email)
    )

    existing_user = result.scalars().first()

    if not existing_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    verify_pass = await run_in_threadpool(
        verify_password,
        existing_user.password,
        user.password
    )

    if not verify_pass:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    return {
        "id": existing_user.id,
        "email": existing_user.email,
        "access_token": create_access_token(existing_user.id),
        "token_type": "bearer",
        "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60
    }

# GET PARTICULAR USER DETAILS
@router.get("/users/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: str,
    current_user: Annotated[models.User, Depends(get_current_user)]
):
    require_path_user(user_id, current_user)
    return current_user



# DELETE USER
@router.delete(
    "/users/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT
)
async def delete_user(
    user_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[models.User, Depends(get_current_user)]
):
    # Check whether the logged-in user owns this account
    require_path_user(user_id, current_user)

    await db.delete(current_user)
    await db.commit()



# GET ALL REPOSITORIES OF A USER
@router.get(
    "/users/{user_id}/repos",
    response_model=list[RepositoryResponse]
)
async def get_user_repositories(
    user_id: str,
    db: Annotated[AsyncSession, Depends(get_db)],
    current_user: Annotated[models.User, Depends(get_current_user)]
):
    require_path_user(user_id, current_user)

    # Fetch all repositories belonging to this user
    result = await db.execute(
        select(models.Repository)
        .options(selectinload(models.Repository.conversation))
        .where(models.Repository.user_id == current_user.id)
    )

    repositories = result.scalars().all()

    return repositories