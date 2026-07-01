from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlmodel import Field, Session, SQLModel, select

from backend.app.core.security import generate_token, hash_password, hash_token, verify_password
from backend.app.models.user import User
from backend.app.services.workspaces import create_default_workspace


class SessionToken(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    user_id: int = Field(index=True, foreign_key="user.id")
    token_hash: str = Field(index=True, unique=True)
    expires_at: datetime = Field(index=True)


def create_session_token(user_id: int) -> str:
    return f"{user_id}:{generate_token()}"


def create_user_and_workspace(
    session: Session,
    *,
    email: str,
    password: str,
    workspace_name: str,
) -> tuple[User, int, str]:
    user = User(email=email, password_hash=hash_password(password), is_admin=False)
    session.add(user)
    session.commit()
    session.refresh(user)
    workspace = create_default_workspace(session, owner_user_id=user.id, name=workspace_name)
    token = create_session_token(user.id)
    session.add(
        SessionToken(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        )
    )
    session.commit()
    return user, workspace.id, token


def store_session_token(session: Session, *, user_id: int, token: str, expires_in_days: int = 7) -> None:
    session.add(
        SessionToken(
            user_id=user_id,
            token_hash=hash_token(token),
            expires_at=datetime.now(timezone.utc) + timedelta(days=expires_in_days),
        )
    )
    session.commit()


def get_current_user_from_token(engine, token: str) -> User | None:
    token_hash = hash_token(token)
    with Session(engine) as session:
        session_token = session.exec(
            select(SessionToken).where(SessionToken.token_hash == token_hash)
        ).first()
        if session_token is None:
            return None
        expires_at = session_token.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at < datetime.now(timezone.utc):
            return None
        return session.get(User, session_token.user_id)


def authenticate_user(session: Session, *, email: str, password: str) -> User | None:
    user = session.exec(select(User).where(User.email == email)).first()
    if user is None or not verify_password(password, user.password_hash):
        return None
    return user
