from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from sqlmodel import Session

from backend.app.api.deps import require_current_user
from backend.app.models.document import Document
from backend.app.services.workspaces import get_workspace_for_owner

router = APIRouter()


@router.get("/workspaces/{workspace_id}/search")
def search_workspace(
    request: Request,
    workspace_id: int,
    q: str = Query(min_length=1),
):
    user = require_current_user(request)
    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        services = request.app.state.services
        query_embedding = services.embedder.embed_text(q)
        results = services.vector_index.search(
            workspace_id=workspace.id,
            query_embedding=query_embedding,
            top_k=10,
        )
        items = []
        for result in results:
            document = session.get(Document, result.document_id)
            items.append(
                {
                    "chunk_id": result.chunk_id,
                    "document_id": result.document_id,
                    "workspace_id": result.workspace_id,
                    "text": result.text,
                    "score": result.score,
                    "metadata": result.metadata,
                    "filename": document.filename if document is not None else "",
                }
            )
        return {
            "items": items,
        }
