from __future__ import annotations

from fastapi import HTTPException, Request, status

from backend.app.models.user import User
from backend.app.services.auth import get_current_user_from_token


def require_current_user(request: Request) -> User:
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
    token = auth_header.removeprefix("Bearer ").strip()
    user = get_current_user_from_token(request.app.state.engine, token)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    return user
