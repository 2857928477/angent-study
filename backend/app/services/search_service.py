from __future__ import annotations

from pathlib import Path

from sqlmodel import Session

from backend.app.models.document import Document


def locate_best_excerpt(
    *,
    session: Session | None,
    workspace_id: int,
    document_id: int,
    query: str,
    vector_index,
    embedder,
) -> dict:
    query_embedding = embedder.embed_text(query)
    results = vector_index.search(workspace_id=workspace_id, query_embedding=query_embedding, top_k=20)
    for result in results:
        if result.document_id != document_id:
            continue
        document = session.get(Document, document_id) if session is not None else None
        storage_path = (
            document.storage_path
            if document is not None
            else str(result.metadata.get("document_path", ""))
        )
        return {
            "document_id": document_id,
            "query": query,
            "matched": True,
            "excerpt": result.text,
            "score": result.score,
            "location": {
                "chunk_id": result.chunk_id,
                "storage_path": storage_path,
                "metadata": result.metadata,
            },
        }
    document = session.get(Document, document_id) if session is not None else None
    return {
        "document_id": document_id,
        "query": query,
        "matched": False,
        "excerpt": "",
        "score": 0.0,
        "location": {
            "chunk_id": "",
            "storage_path": document.storage_path if document is not None else "",
            "metadata": {},
        },
    }


def scan_storage_files(root: Path) -> dict:
    files = [str(path) for path in root.rglob("*") if path.is_file()]
    return {
        "status": f"scanned {len(files)} files",
        "count": len(files),
        "files": files[:50],
    }
