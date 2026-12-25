import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Diet, User
from app.services.cities import canonical_city
from app.services.errors import ConflictError, UnauthorizedError
from app.services.preferences import normalize_allergens

JWT_ISSUER = os.getenv("JWT_ISSUER") or "http://127.0.0.1:8000"
MCP_RESOURCE_URL = (
    os.getenv("MCP_RESOURCE_URL") or "http://127.0.0.1:8000/mcp"
)
ACCESS_TOKEN_TTL = timedelta(hours=1)
PASSWORD_HASHER = PasswordHash.recommended()
_DEVELOPMENT_SECRET = secrets.token_urlsafe(48)
_DUMMY_PASSWORD_HASH = PASSWORD_HASHER.hash(secrets.token_urlsafe(24))


def _jwt_secret() -> str:
    return os.getenv("JWT_SECRET") or _DEVELOPMENT_SECRET


def issue_access_token(user_id: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": user_id,
            "iss": JWT_ISSUER,
            "aud": MCP_RESOURCE_URL,
            "iat": now,
            "exp": now + ACCESS_TOKEN_TTL,
            "jti": secrets.token_urlsafe(16),
            "scope": ["twiggy"],
        },
        _jwt_secret(),
        algorithm="HS256",
    )


def decode_access_token(token: str) -> dict[str, Any] | None:
    try:
        payload = jwt.decode(
            token,
            _jwt_secret(),
            algorithms=["HS256"],
            audience=MCP_RESOURCE_URL,
            issuer=JWT_ISSUER,
            options={"require": ["exp", "iat", "iss", "aud", "sub", "jti"]},
        )
    except jwt.InvalidTokenError:
        return None
    return payload


def authenticate_access_token(session: Session, token: str) -> User | None:
    payload = decode_access_token(token)
    if payload is None or not isinstance(payload.get("sub"), str):
        return None
    return session.get(User, payload["sub"])


def create_eval_token(
    session: Session,
    *,
    diet: Diet,
    allergens: list[str],
    city: str,
    budget: int,
) -> str:
    user = User(
        diet=diet,
        allergens=normalize_allergens(allergens),
        city=city,
        default_budget=budget,
    )
    session.add(user)
    session.flush()
    return issue_access_token(user.id)


def register_user(
    session: Session,
    *,
    email: str,
    password: str,
    address: str | None,
    city: str | None,
    diet: Diet,
    allergens: list[str],
    default_budget: int,
) -> str:
    normalized_email = email.strip().casefold()
    if session.scalar(select(User.id).where(User.email == normalized_email)):
        raise ConflictError("An account with that email already exists")

    user = User(
        email=normalized_email,
        password_hash=PASSWORD_HASHER.hash(password),
        address=address,
        city=canonical_city(session, city),
        diet=diet,
        allergens=normalize_allergens(allergens),
        default_budget=default_budget,
    )
    session.add(user)
    session.flush()
    return issue_access_token(user.id)


def login_user(session: Session, *, email: str, password: str) -> str:
    normalized_email = email.strip().casefold()
    user = session.scalar(select(User).where(User.email == normalized_email))
    password_hash = (
        user.password_hash
        if user is not None and user.password_hash is not None
        else _DUMMY_PASSWORD_HASH
    )
    password_matches = PASSWORD_HASHER.verify(password, password_hash)
    if user is None or user.password_hash is None or not password_matches:
        raise UnauthorizedError()
    return issue_access_token(user.id)
