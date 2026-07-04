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
    cached_text = document.extra_metadata.get("extracted_text")
    if isinstance(cached_text, str) and cached_text.strip():
        text = cached_text
    elif file_path.exists():
        try:
            text = extract_text_from_document(file_path, mime_type=document.mime_type)
        except Exception:
            text = ""
    else:
        text = ""
    sections = split_into_sections(text)
    file_bytes = file_path.read_bytes() if file_path.exists() else b""
    document_kind = classify_document_kind(document.filename, file_bytes, mime_type=document.mime_type)
    ocr_required = _compute_ocr_required(document=document, document_kind=document_kind, preview_text=text)
    return {
        "document_kind": document_kind,
        "ocr_required": ocr_required,
        "preview_excerpt": text[:1000],
        "preview_sections": [section.heading for section in sections[:8]],
    }


def _compute_ocr_required(*, document: Document, document_kind: str, preview_text: str) -> bool:
    if document_kind == "image":
        return True
    if document_kind == "pdf":
        if bool(document.extra_metadata.get("ocr_used")):
            return True
        return not preview_text.strip()
    return document_kind == "unknown"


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
