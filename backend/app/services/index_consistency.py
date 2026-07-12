from __future__ import annotations

from dataclasses import dataclass

from sqlmodel import Session

from backend.app.models.document import DocumentStatus
from backend.app.services.documents import list_documents


@dataclass(frozen=True, slots=True)
class WorkspaceIndexConsistency:
    document_count: int
    missing_document_ids: tuple[int, ...]
    orphaned_document_ids: tuple[int, ...]


def inspect_workspace_index(
    session: Session,
    *,
    workspace_id: int,
    vector_index,
) -> WorkspaceIndexConsistency:
    documents = list_documents(session, workspace_id=workspace_id)
    document_ids = {int(document.id) for document in documents if document.id is not None}
    completed_ids = {
        int(document.id)
        for document in documents
        if document.id is not None and document.status == DocumentStatus.completed
    }
    indexed_ids = {
        int(chunk.document_id)
        for chunk in vector_index.list_chunks(workspace_id=workspace_id)
    }
    return WorkspaceIndexConsistency(
        document_count=len(documents),
        missing_document_ids=tuple(sorted(completed_ids - indexed_ids)),
        orphaned_document_ids=tuple(sorted(indexed_ids - document_ids)),
    )
