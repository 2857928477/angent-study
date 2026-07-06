from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, status
from sqlmodel import Session

from backend.app.api.deps import require_current_user
from backend.app.schemas.qa import QAAskRequest, QAAskResponse
from backend.app.services.qa import ask_workspace_question
from backend.app.services.workspaces import get_workspace_for_owner

router = APIRouter()


@router.post("/workspaces/{workspace_id}/qa/ask", response_model=QAAskResponse)
def ask_workspace_question_endpoint(
    workspace_id: int,
    request: Request,
    payload: QAAskRequest,
) -> QAAskResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        try:
            result = ask_workspace_question(
                session=session,
                workspace_id=workspace.id,
                question=payload.question,
                mode=payload.mode,
                document_id=payload.document_id,
                tags=payload.tags,
                file_extension=payload.file_extension,
                vector_index=request.app.state.services.vector_index,
                embedder=request.app.state.services.embedder,
                chat_provider=request.app.state.services.chat_provider,
                rerank_provider=request.app.state.services.rerank_provider,
                base_dir=request.app.state.settings.data_dir,
            )
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
        return QAAskResponse(**result)
