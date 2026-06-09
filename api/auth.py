import secrets
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

# Ganti password dashboard di sini
DASHBOARD_PASSWORD = "empasguard2026"

_active_tokens: set[str] = set()


def create_token() -> str:
    token = secrets.token_urlsafe(32)
    _active_tokens.add(token)
    return token


def revoke_token(token: str | None) -> None:
    if token:
        _active_tokens.discard(token)


def is_valid_token(token: str | None) -> bool:
    return bool(token and token in _active_tokens)


def verify_password(password: str) -> bool:
    return password == DASHBOARD_PASSWORD


def require_auth(authorization: Annotated[str | None, Header()] = None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Login diperlukan.",
        )
    token = authorization.removeprefix("Bearer ").strip()
    if not is_valid_token(token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session tidak valid. Login ulang.",
        )
    return token
