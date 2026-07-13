from __future__ import annotations

from sqlmodel import Session, select

from backend.app.models.conversation import Conversation
from backend.app.models.document import Document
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


def rename_workspace(session: Session, *, workspace: Workspace, name: str) -> Workspace:
    workspace.name = name
    session.add(workspace)
    session.commit()
    session.refresh(workspace)
    return workspace


def delete_empty_workspace(session: Session, *, workspace: Workspace) -> None:
    owned_count = len(list_workspaces_for_owner(session, owner_user_id=workspace.owner_user_id))
    if owned_count <= 1:
        raise ValueError("Cannot delete the last workspace")

    has_document = session.exec(
        select(Document.id).where(Document.workspace_id == workspace.id)
    ).first()
    has_conversation = session.exec(
        select(Conversation.id).where(Conversation.workspace_id == workspace.id)
    ).first()
    if has_document is not None or has_conversation is not None:
        raise ValueError("Workspace is not empty")

    session.delete(workspace)
    session.commit()
