from __future__ import annotations

from pathlib import Path

from sqlmodel import Session

from backend.app.models.document import Document
from backend.app.services.extractors import extract_text_from_document
from backend.app.services.ingestion import classify_document_kind, split_into_sections


def get_document_with_access(session: Session, *, document_id: int, workspace_id: int) -> Document | None:
    document = session.get(Document, document_id)
    if document is None or document.workspace_id != workspace_id:
        return None
    return document


def build_document_preview(document: Document, *, base_dir: Path) -> dict:
    file_path = base_dir / document.storage_path
    text = ""
    if file_path.exists():
        if document.extra_metadata.get("ocr_used") and isinstance(document.extra_metadata.get("extracted_text"), str):
            text = str(document.extra_metadata["extracted_text"])
        else:
            try:
                text = extract_text_from_document(file_path, mime_type=document.mime_type)
            except Exception:
                text = ""
    sections = split_into_sections(text)
    file_bytes = file_path.read_bytes() if file_path.exists() else b""
    document_kind = classify_document_kind(document.filename, file_bytes, mime_type=document.mime_type)
    return {
        "document_kind": document_kind,
        "ocr_required": document_kind in {"pdf", "image", "unknown"},
        "preview_excerpt": text[:1000],
        "preview_sections": [section.heading for section in sections[:8]],
    }


def update_document_tags(session: Session, *, document: Document, tags: list[str]) -> Document:
    deduped_tags: list[str] = []
    seen: set[str] = set()
    for tag in tags:
        cleaned = tag.strip()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        deduped_tags.append(cleaned)
    document.tags = deduped_tags
    session.add(document)
    session.commit()
    session.refresh(document)
    return document
