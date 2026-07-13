from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlmodel import Session

from backend.app.api.deps import require_current_user
from backend.app.schemas.workspace import (
    WorkspaceCreate,
    WorkspaceListResponse,
    WorkspaceResponse,
    WorkspaceUpdate,
)
from backend.app.services.workspaces import (
    create_workspace,
    delete_empty_workspace,
    get_workspace_for_owner,
    list_workspaces_for_owner,
    rename_workspace,
)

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


@router.patch("/workspaces/{workspace_id}", response_model=WorkspaceResponse)
def patch_workspace(
    workspace_id: int,
    payload: WorkspaceUpdate,
    request: Request,
) -> WorkspaceResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(
            session,
            workspace_id=workspace_id,
            owner_user_id=user.id,
        )
        if workspace is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found",
            )
        updated = rename_workspace(session, workspace=workspace, name=payload.name)
        return _workspace_payload(updated)


@router.delete("/workspaces/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(workspace_id: int, request: Request) -> Response:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(
            session,
            workspace_id=workspace_id,
            owner_user_id=user.id,
        )
        if workspace is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found",
            )
        try:
            delete_empty_workspace(session, workspace=workspace)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from exc
        return Response(status_code=status.HTTP_204_NO_CONTENT)
