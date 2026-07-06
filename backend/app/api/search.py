from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from sqlmodel import Session

from backend.app.api.deps import require_current_user
from backend.app.models.document import Document
from backend.app.services.documents import list_documents
from backend.app.services.search import (
    combine_search_candidates,
    filter_documents_for_search,
    filter_search_results,
    rank_keyword_candidates,
)
from backend.app.services.search_service import build_excerpt_location
from backend.app.services.workspaces import get_workspace_for_owner

router = APIRouter()
_SEARCH_QUERY_CHAR_LIMIT = 500


@router.get("/workspaces/{workspace_id}/search")
def search_workspace(
    request: Request,
    workspace_id: int,
    q: str = Query(min_length=1),
    mode: Literal["semantic", "keyword", "hybrid"] = Query(default="hybrid"),
    document_id: int | None = Query(default=None),
    tags: list[str] | None = Query(default=None),
    file_extension: str | None = Query(default=None),
):
    user = require_current_user(request)
    query = q.strip()
    if not query:
        raise HTTPException(status_code=422, detail="Search query is required")
    if len(query) > _SEARCH_QUERY_CHAR_LIMIT:
        raise HTTPException(
            status_code=422,
            detail=f"Search query must be {_SEARCH_QUERY_CHAR_LIMIT} characters or fewer",
        )
    if not any(character.isalnum() for character in query):
        raise HTTPException(status_code=422, detail="Search query must include searchable text")

    with Session(request.app.state.engine) as session:
        workspace = get_workspace_for_owner(session, workspace_id=workspace_id, owner_user_id=user.id)
        if workspace is None:
            raise HTTPException(status_code=404, detail="Workspace not found")
        documents = list_documents(session, workspace_id=workspace.id)
        documents_by_id = {document.id: document for document in documents}
        eligible_documents_by_id = filter_documents_for_search(
            documents_by_id=documents_by_id,
            document_id=document_id,
            tags=tags,
            file_extension=file_extension,
        )
        if not eligible_documents_by_id:
            return {"items": []}

        services = request.app.state.services
        search_limit = 100
        semantic_results = []
        if mode in {"semantic", "hybrid"}:
            query_embedding = services.embedder.embed_text(query)
            semantic_results = services.vector_index.search(
                workspace_id=workspace.id,
                query_embedding=query_embedding,
                top_k=search_limit,
            )

        keyword_results = []
        if mode in {"keyword", "hybrid"}:
            keyword_results = rank_keyword_candidates(
                workspace_id=workspace.id,
                query=query,
                candidates=services.vector_index.list_chunks(workspace_id=workspace.id),
            )

        if mode == "semantic":
            results = semantic_results
        elif mode == "keyword":
            results = keyword_results
        else:
            results = combine_search_candidates(
                semantic_results=semantic_results,
                keyword_results=keyword_results,
                top_k=search_limit,
            )
        results = [result for result in results if result.score > 0]

        results = filter_search_results(
            results=results,
            documents_by_id=eligible_documents_by_id,
            document_id=document_id,
            tags=tags,
            file_extension=file_extension,
        )[:10]
        items = []
        for result in results:
            document = eligible_documents_by_id.get(result.document_id) or session.get(Document, result.document_id)
            location = build_excerpt_location(
                document=document,
                excerpt=result.text,
                metadata=result.metadata,
                base_dir=request.app.state.settings.data_dir,
            )
            items.append(
                {
                    "chunk_id": result.chunk_id,
                    "document_id": result.document_id,
                    "workspace_id": result.workspace_id,
                    "text": result.text,
                    "score": result.score,
                    "metadata": result.metadata,
                    "filename": document.filename if document is not None else "",
                    "storage_path": location["storage_path"],
                    "section_heading": location["section_heading"],
                    "section_index": location["section_index"],
                }
            )
        return {
            "items": items,
        }
