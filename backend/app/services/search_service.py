from __future__ import annotations

from pathlib import Path

from sqlmodel import Session

from backend.app.models.document import Document, DocumentStatus
from backend.app.services.extractors import extract_text_from_document
from backend.app.services.ingestion import split_into_sections


def locate_best_excerpt(
    *,
    session: Session | None,
    workspace_id: int,
    document_id: int,
    query: str,
    vector_index,
    embedder,
    base_dir: Path | None = None,
) -> dict:
    query_embedding = embedder.embed_text(query)
    results = vector_index.search(workspace_id=workspace_id, query_embedding=query_embedding, top_k=20)
    document = session.get(Document, document_id) if session is not None else None
    if document is not None and document.workspace_id != workspace_id:
        document = None
    if session is not None and document is None:
        return {
            "document_id": document_id,
            "query": query,
            "matched": False,
            "excerpt": "",
            "score": 0.0,
            "location": {
                "chunk_id": "",
                **build_excerpt_location(document=None, excerpt="", metadata={}, base_dir=base_dir),
                "metadata": {},
            },
        }
    if document is not None and document.status != DocumentStatus.completed:
        return {
            "document_id": document_id,
            "query": query,
            "matched": False,
            "excerpt": "",
            "score": 0.0,
            "location": {
                "chunk_id": "",
                **build_excerpt_location(document=document, excerpt="", metadata={}, base_dir=base_dir),
                "metadata": {},
            },
        }
    for result in results:
        if result.document_id != document_id:
            continue
        location = build_excerpt_location(
            document=document,
            excerpt=result.text,
            metadata=result.metadata,
            base_dir=base_dir,
        )
        return {
            "document_id": document_id,
            "query": query,
            "matched": True,
            "excerpt": result.text,
            "score": result.score,
            "location": {"chunk_id": result.chunk_id, **location, "metadata": result.metadata},
        }
    return {
        "document_id": document_id,
        "query": query,
        "matched": False,
        "excerpt": "",
        "score": 0.0,
        "location": {
            "chunk_id": "",
            **build_excerpt_location(document=document, excerpt="", metadata={}, base_dir=base_dir),
            "metadata": {},
        },
    }


def build_excerpt_location(
    *,
    document: Document | None,
    excerpt: str,
    metadata: dict,
    base_dir: Path | None,
) -> dict:
    storage_path = document.storage_path if document is not None else str(metadata.get("document_path", ""))
    text = _read_document_text(document=document, base_dir=base_dir)
    section_heading = ""
    section_index = -1
    if text and excerpt:
        section_heading, section_index = _find_section_for_excerpt(text=text, excerpt=excerpt)
    return {
        "storage_path": storage_path,
        "section_heading": section_heading,
        "section_index": section_index,
    }


def _read_document_text(*, document: Document | None, base_dir: Path | None) -> str:
    if document is None:
        return ""
    extracted_text = document.extra_metadata.get("extracted_text")
    if isinstance(extracted_text, str) and extracted_text.strip():
        return extracted_text
    if base_dir is None or not document.storage_path:
        return ""
    file_path = base_dir / document.storage_path
    if not file_path.exists():
        return ""
    try:
        return extract_text_from_document(file_path, mime_type=document.mime_type)
    except Exception:
        return ""


def _find_section_for_excerpt(*, text: str, excerpt: str) -> tuple[str, int]:
    normalized_excerpt = _normalize_excerpt(excerpt)
    if not normalized_excerpt:
        return "", -1
    sections = split_into_sections(text)
    best_heading = ""
    best_index = -1
    best_score = 0.0
    for index, section in enumerate(sections):
        section_text = f"{section.heading}\n{section.body}"
        normalized_section = _normalize_excerpt(section_text)
        if normalized_excerpt in normalized_section:
            return section.heading, index
        score = _token_overlap_score(normalized_excerpt, normalized_section)
        if score > best_score:
            best_score = score
            best_heading = section.heading
            best_index = index
    if best_score > 0:
        return best_heading, best_index
    return "", -1


def _normalize_excerpt(value: str) -> str:
    return " ".join(value.lower().split())


def _token_overlap_score(left: str, right: str) -> float:
    left_tokens = set(left.split())
    right_tokens = set(right.split())
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens.intersection(right_tokens)) / len(left_tokens)


def scan_storage_files(root: Path) -> dict:
    files = [str(path) for path in root.rglob("*") if path.is_file()]
    return {
        "status": f"scanned {len(files)} files",
        "count": len(files),
        "files": files[:50],
    }
