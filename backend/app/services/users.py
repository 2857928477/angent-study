from __future__ import annotations

from sqlalchemy import Engine
from sqlmodel import Session, select

from backend.app.core.security import hash_password, verify_password
from backend.app.models.user import User


def create_user(session: Session, *, email: str, password: str, is_admin: bool = False) -> User:
    user = User(email=email, password_hash=hash_password(password), is_admin=is_admin)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def authenticate_user(session: Session, *, email: str, password: str) -> User | None:
    user = session.exec(select(User).where(User.email == email)).first()
    if user is None:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user

