from datetime import datetime, timedelta, timezone
import re

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError
from pydantic import BaseModel, Field, field_validator
from pwdlib import PasswordHash
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database.connection import get_db
from app.models.lecture import Lecture
from app.models.user import User

router = APIRouter(prefix="/auth", tags=["Authentication"])
bearer_scheme = HTTPBearer(auto_error=False)
password_hash = PasswordHash.recommended()
TOKEN_LIFETIME = timedelta(hours=12)
TOKEN_ISSUER = "lecture-companion"
DUMMY_PASSWORD_HASH = password_hash.hash("nonexistent-account-password")


class Credentials(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            raise ValueError("A valid email address is required")
        return email


class AccessToken(BaseModel):
    access_token: str
    token_type: str = "bearer"


def _token_secret() -> str:
    if len(settings.jwt_secret_key.encode("utf-8")) < 32:
        raise HTTPException(
            status_code=503,
            detail="JWT_SECRET_KEY must contain at least 32 bytes",
        )
    return settings.jwt_secret_key


def _issue_token(user: User) -> AccessToken:
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": str(user.id),
            "iss": TOKEN_ISSUER,
            "iat": now,
            "exp": now + TOKEN_LIFETIME,
        },
        _token_secret(),
        algorithm="HS256",
    )
    return AccessToken(access_token=token)


@router.post("/register", response_model=AccessToken, status_code=201)
def register(credentials: Credentials, db: Session = Depends(get_db)):
    _token_secret()
    if db.query(User.id).filter(User.email == credentials.email).first():
        raise HTTPException(status_code=409, detail="Email is already registered")

    is_first_user = db.query(User.id).first() is None
    user = User(
        email=credentials.email,
        password_hash=password_hash.hash(credentials.password),
    )
    db.add(user)
    try:
        db.flush()
        if is_first_user:
            db.query(Lecture).filter(Lecture.owner_id.is_(None)).update(
                {Lecture.owner_id: user.id},
                synchronize_session=False,
            )
        db.commit()
        db.refresh(user)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Email is already registered",
        ) from exc
    return _issue_token(user)


@router.post("/login", response_model=AccessToken)
def login(credentials: Credentials, db: Session = Depends(get_db)):
    _token_secret()
    user = db.query(User).filter(User.email == credentials.email).first()
    if user is None or not password_hash.verify(
        credentials.password,
        user.password_hash if user else DUMMY_PASSWORD_HASH,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Email or password is incorrect",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return _issue_token(user)


def user_from_token(token: str, db: Session) -> User:
    try:
        payload = jwt.decode(
            token,
            _token_secret(),
            algorithms=["HS256"],
            issuer=TOKEN_ISSUER,
            options={"require": ["sub", "exp", "iss"]},
        )
        user_id = int(payload["sub"])
    except HTTPException:
        raise
    except (InvalidTokenError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user_from_token(credentials.credentials, db)


@router.get("/me")
def get_me(user: User = Depends(get_current_user)):
    return {"id": user.id, "email": user.email}
