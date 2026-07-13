from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response, status
from sqlmodel import Session

from backend.app.api.deps import require_current_user
from backend.app.models.document import DocumentStatus
from backend.app.schemas.summary import DocumentSummaryResponse
from backend.app.services.documents_detail import get_document_with_access
from backend.app.services.exports import get_cached_summary_result, render_document_summary_markdown
from backend.app.services.summary import summarize_document
from backend.app.services.workspaces import get_workspace_for_owner

router = APIRouter()


@router.post(
    "/workspaces/{workspace_id}/documents/{document_id}/summary",
    response_model=DocumentSummaryResponse,
)
def summarize_workspace_document(
    workspace_id: int,
    document_id: int,
    request: Request,
) -> DocumentSummaryResponse:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        document = get_document_with_access(session, document_id=document_id, workspace_id=workspace.id)
        if document is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        if document.status != DocumentStatus.completed:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Document is not ready for summary",
            )
        result = summarize_document(
            session=session,
            workspace_id=workspace.id,
            document=document,
            vector_index=request.app.state.services.vector_index,
            chat_provider=request.app.state.services.chat_provider,
            base_dir=request.app.state.settings.data_dir,
        )
        return DocumentSummaryResponse(**result)


@router.get("/workspaces/{workspace_id}/documents/{document_id}/summary/export")
def export_workspace_document_summary(
    workspace_id: int,
    document_id: int,
    request: Request,
) -> Response:
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
        document = get_document_with_access(session, document_id=document_id, workspace_id=workspace.id)
        if document is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        cached = get_cached_summary_result(document)
        if cached is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Generate the document summary before exporting it",
            )
        content = render_document_summary_markdown(document=document, summary=cached)
        return Response(
            content=content,
            media_type="text/markdown; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="document-{document.id}-summary.md"'},
        )
