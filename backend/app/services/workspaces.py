from __future__ import annotations

from sqlmodel import Session, select

from backend.app.models.workspace import Workspace


def create_default_workspace(session: Session, *, owner_user_id: int, name: str) -> Workspace:
    workspace = Workspace(name=name, owner_user_id=owner_user_id)
    session.add(workspace)
    session.commit()
    session.refresh(workspace)
    return workspace


def get_workspace_for_owner(session: Session, *, workspace_id: int, owner_user_id: int) -> Workspace | None:
    return session.exec(
        select(Workspace).where(
            Workspace.id == workspace_id,
            Workspace.owner_user_id == owner_user_id,
        )
    ).first()


def list_workspaces_for_owner(session: Session, *, owner_user_id: int) -> list[Workspace]:
    return list(
        session.exec(
            select(Workspace).where(Workspace.owner_user_id == owner_user_id).order_by(Workspace.id.asc())
        ).all()
    )


def create_workspace(session: Session, *, owner_user_id: int, name: str) -> Workspace:
    workspace = Workspace(name=name, owner_user_id=owner_user_id)
    session.add(workspace)
    session.commit()
    session.refresh(workspace)
    return workspace

