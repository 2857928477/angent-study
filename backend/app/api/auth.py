from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from sqlmodel import Session, select

from backend.app.core.config import Settings
from backend.app.core.security import generate_token
from backend.app.models.user import User
from backend.app.models.workspace import Workspace
from backend.app.schemas.auth import (
    AuthCredentials,
    AuthResponse,
    AuthUserResponse,
    WorkspaceResponse,
)
from backend.app.services.auth import (
    authenticate_user,
    create_user_and_workspace,
    store_session_token,
)

router = APIRouter()


def _user_payload(user: User) -> AuthUserResponse:
    return AuthUserResponse(id=user.id, email=user.email, is_admin=user.is_admin)


def _workspace_payload(workspace) -> WorkspaceResponse:
    return WorkspaceResponse(id=workspace.id, name=workspace.name, owner_user_id=workspace.owner_user_id)


@router.post("/login", response_model=AuthResponse)
def login(credentials: AuthCredentials, request: Request) -> AuthResponse:
    with Session(request.app.state.engine) as session:
        user = authenticate_user(session, email=credentials.email, password=credentials.password)
        if user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
        workspace = session.exec(
            select(Workspace).where(Workspace.owner_user_id == user.id).order_by(Workspace.id.asc())
        ).first()
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        token = generate_token()
        store_session_token(session, user_id=user.id, token=token)
        return AuthResponse(
            access_token=token,
            user=_user_payload(user),
            current_workspace=_workspace_payload(workspace),
        )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(credentials: AuthCredentials, request: Request) -> AuthResponse:
    settings: Settings = request.app.state.settings
    with Session(request.app.state.engine) as session:
        user, workspace_id, token = create_user_and_workspace(
            session,
            email=credentials.email,
            password=credentials.password,
            workspace_name=settings.default_workspace_name,
        )
        workspace = session.get(Workspace, workspace_id)
        return AuthResponse(
            access_token=token,
            user=_user_payload(user),
            current_workspace=_workspace_payload(workspace),
        )
