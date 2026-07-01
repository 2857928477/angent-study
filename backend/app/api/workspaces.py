from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from sqlmodel import Session

from backend.app.api.deps import require_current_user
from backend.app.schemas.workspace import WorkspaceCreate, WorkspaceListResponse, WorkspaceResponse
from backend.app.services.workspaces import create_workspace, list_workspaces_for_owner

router = APIRouter()


def _workspace_payload(workspace) -> WorkspaceResponse:
    return WorkspaceResponse(id=workspace.id, name=workspace.name, owner_user_id=workspace.owner_user_id)


@router.get("/workspaces", response_model=WorkspaceListResponse)
def get_workspaces(request: Request) -> WorkspaceListResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspaces = list_workspaces_for_owner(session, owner_user_id=user.id)
        return WorkspaceListResponse(items=[_workspace_payload(item) for item in workspaces])


@router.post("/workspaces", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
def post_workspace(payload: WorkspaceCreate, request: Request) -> WorkspaceResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = create_workspace(session, owner_user_id=user.id, name=payload.name)
        return _workspace_payload(workspace)

