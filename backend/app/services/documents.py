from __future__ import annotations

import hashlib
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import update
from sqlmodel import Session, select

from backend.app.models.document import Document, DocumentStatus
from backend.app.services.storage import build_document_storage_path

DocumentImportOutcome = str


@dataclass
class DocumentImportResult:
    document: Document
    outcome: DocumentImportOutcome
    should_enqueue: bool


def calculate_file_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def ensure_document_storage_root(base_dir: Path, storage_path: Path) -> Path:
    full_path = base_dir / storage_path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    return full_path


def _resolve_document_storage_path(base_dir: Path, storage_path: str) -> Path:
    full_path = (base_dir / Path(storage_path)).resolve()
    full_path.relative_to(base_dir.resolve())
    return full_path


def _get_document_by_hash(session: Session, *, workspace_id: int, file_hash: str) -> Document | None:
    return session.exec(
        select(Document).where(
            Document.workspace_id == workspace_id,
            Document.file_hash == file_hash,
        )
    ).first()


def _get_document_by_filename(session: Session, *, workspace_id: int, filename: str) -> Document | None:
    statement = (
        select(Document)
        .where(
            Document.workspace_id == workspace_id,
            Document.filename == filename,
        )
        .order_by(Document.id.desc())
    )
    return session.exec(statement).first()


def _reset_existing_document(
    session: Session,
    *,
    document: Document,
    filename: str,
    content: bytes,
    base_dir: Path,
    mime_type: str,
    file_hash: str,
) -> Document:
    storage_rel_path = Path(document.storage_path) if document.storage_path else build_document_storage_path(
        workspace_id=str(document.workspace_id),
        document_id=str(document.id),
        filename=filename,
    )
    storage_path = ensure_document_storage_root(base_dir, storage_rel_path)
    storage_path.write_bytes(content)

    document.filename = filename
    document.file_extension = Path(filename).suffix.lower().lstrip(".")
    document.file_hash = file_hash
    document.storage_path = str(storage_rel_path).replace("\\", "/")
    document.mime_type = mime_type
    document.file_size = len(content)
    document.page_count = 0
    document.status = DocumentStatus.pending
    document.extra_metadata = {}
    document.updated_at = datetime.now(timezone.utc)
    session.add(document)
    session.commit()
    session.refresh(document)
    return document


def create_document_record(
    session: Session,
    *,
    workspace_id: int,
    owner_user_id: int,
    filename: str,
    content: bytes,
    base_dir: Path,
    mime_type: str = "",
) -> Document:
    return create_document_record_with_outcome(
        session,
        workspace_id=workspace_id,
        owner_user_id=owner_user_id,
        filename=filename,
        content=content,
        base_dir=base_dir,
        mime_type=mime_type,
    ).document


def create_document_record_with_outcome(
    session: Session,
    *,
    workspace_id: int,
    owner_user_id: int,
    filename: str,
    content: bytes,
    base_dir: Path,
    mime_type: str = "",
) -> DocumentImportResult:
    file_hash = calculate_file_hash(content)
    existing = _get_document_by_hash(session, workspace_id=workspace_id, file_hash=file_hash)
    if existing is not None:
        return DocumentImportResult(document=existing, outcome="duplicate", should_enqueue=False)

    existing_by_name = _get_document_by_filename(session, workspace_id=workspace_id, filename=filename)
    if existing_by_name is not None:
        should_enqueue = existing_by_name.status not in {DocumentStatus.pending, DocumentStatus.processing}
        return DocumentImportResult(
            document=_reset_existing_document(
                session,
                document=existing_by_name,
                filename=filename,
                content=content,
                base_dir=base_dir,
                mime_type=mime_type,
                file_hash=file_hash,
            ),
            outcome="refreshed",
            should_enqueue=should_enqueue,
        )

    document = Document(
        workspace_id=workspace_id,
        owner_user_id=owner_user_id,
        filename=filename,
        file_extension=Path(filename).suffix.lower().lstrip("."),
        file_hash=file_hash,
        storage_path="",
        mime_type=mime_type,
        file_size=len(content),
        status=DocumentStatus.pending,
    )
    session.add(document)
    session.commit()
    session.refresh(document)

    storage_rel_path = build_document_storage_path(
        workspace_id=str(workspace_id),
        document_id=str(document.id),
        filename=filename,
    )
    storage_path = ensure_document_storage_root(base_dir, storage_rel_path)
    storage_path.write_bytes(content)
    document.storage_path = str(storage_rel_path).replace("\\", "/")
    session.add(document)
    session.commit()
    session.refresh(document)
    return DocumentImportResult(document=document, outcome="created", should_enqueue=True)


def list_documents(session: Session, *, workspace_id: int) -> list[Document]:
    statement = select(Document).where(Document.workspace_id == workspace_id).order_by(Document.id.desc())
    return list(session.exec(statement).all())


def claim_pending_document(session: Session, *, document_id: int) -> Document | None:
    claimed_at = datetime.now(timezone.utc)
    result = session.execute(
        update(Document)
        .where(
            Document.id == document_id,
            Document.status == DocumentStatus.pending,
        )
        .values(
            status=DocumentStatus.processing,
            updated_at=claimed_at,
        )
        .execution_options(synchronize_session=False)
    )
    session.commit()
    if result.rowcount != 1:
        return None

    claimed = session.get(Document, document_id)
    if claimed is None:
        return None
    session.refresh(claimed)
    return claimed


def mark_document_for_reindex(session: Session, *, document: Document) -> Document:
    metadata = dict(document.extra_metadata)
    metadata.pop("ocr_error", None)
    metadata.pop("ocr_used", None)
    metadata.pop("extracted_text", None)
    document.extra_metadata = metadata
    document.status = DocumentStatus.pending
    document.updated_at = datetime.now(timezone.utc)
    session.add(document)
    session.commit()
    session.refresh(document)
    return document


def mark_workspace_documents_for_reindex(
    session: Session,
    *,
    workspace_id: int,
    document_ids: set[int] | None = None,
) -> tuple[list[Document], list[Document]]:
    documents = list_documents(session, workspace_id=workspace_id)
    refreshed_documents: list[Document] = []
    queued_documents: list[Document] = []
    for document in documents:
        if document_ids is not None and document.id not in document_ids:
            refreshed_documents.append(document)
            continue
        if document.status in {DocumentStatus.pending, DocumentStatus.processing}:
            refreshed_documents.append(document)
            continue
        refreshed = mark_document_for_reindex(session, document=document)
        refreshed_documents.append(refreshed)
        queued_documents.append(refreshed)
    return refreshed_documents, queued_documents


def rename_document_record(session: Session, *, document: Document, filename: str, base_dir: Path) -> Document:
    sanitized = Path(filename).name.strip()
    if not sanitized:
        raise ValueError("Filename is required")

    new_extension = Path(sanitized).suffix.lower().lstrip(".")
    if new_extension != document.file_extension:
        raise ValueError("File extension cannot change during rename")

    existing = _get_document_by_filename(session, workspace_id=document.workspace_id, filename=sanitized)
    if existing is not None and existing.id != document.id:
        raise FileExistsError("A document with this filename already exists")

    current_storage_path = _resolve_document_storage_path(base_dir, document.storage_path)
    next_storage_rel_path = build_document_storage_path(
        workspace_id=str(document.workspace_id),
        document_id=str(document.id),
        filename=sanitized,
    )
    next_storage_path = ensure_document_storage_root(base_dir, next_storage_rel_path)
    if current_storage_path != next_storage_path:
        if not current_storage_path.exists():
            raise FileNotFoundError("Document storage file is missing")
        current_storage_path.replace(next_storage_path)

    document.filename = sanitized
    document.storage_path = str(next_storage_rel_path).replace("\\", "/")
    return mark_document_for_reindex(session, document=document)


def delete_document_record(session: Session, *, document: Document, base_dir: Path, vector_index) -> None:
    vector_index.delete_document(workspace_id=document.workspace_id, document_id=document.id)

    if document.storage_path:
        storage_path = _resolve_document_storage_path(base_dir, document.storage_path)
        document_root = storage_path.parent.parent
        if document_root.exists():
            shutil.rmtree(document_root)
        elif storage_path.exists():
            storage_path.unlink()

    session.delete(document)
    session.commit()
