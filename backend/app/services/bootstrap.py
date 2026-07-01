from __future__ import annotations

from sqlmodel import Session, select

from backend.app.core.config import Settings
from backend.app.core.security import hash_password
from backend.app.models.user import User
from backend.app.models.workspace import Workspace


def bootstrap_initial_data(session: Session, settings: Settings) -> None:
    existing_admin = session.exec(select(User).where(User.email == settings.initial_admin_email)).first()
    if existing_admin is None:
        admin = User(
            email=settings.initial_admin_email,
            password_hash=hash_password(settings.initial_admin_password),
            is_admin=True,
        )
        session.add(admin)
        session.commit()
        session.refresh(admin)
    else:
        admin = existing_admin

    existing_workspace = session.exec(select(Workspace).where(Workspace.owner_user_id == admin.id)).first()
    if existing_workspace is None:
        workspace = Workspace(
            name=settings.default_workspace_name,
            owner_user_id=admin.id,
        )
        session.add(workspace)
        session.commit()

