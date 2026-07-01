from __future__ import annotations

import hashlib
from pathlib import Path

from sqlmodel import Session, select

from backend.app.models.document import Document, DocumentStatus
from backend.app.services.storage import build_document_storage_path


def calculate_file_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def ensure_document_storage_root(base_dir: Path, storage_path: Path) -> Path:
    full_path = base_dir / storage_path
    full_path.parent.mkdir(parents=True, exist_ok=True)
    return full_path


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
    file_hash = calculate_file_hash(content)
    existing = session.exec(
        select(Document).where(
            Document.workspace_id == workspace_id,
            Document.file_hash == file_hash,
        )
    ).first()
    if existing is not None:
        return existing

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
    return document


def list_documents(session: Session, *, workspace_id: int) -> list[Document]:
    statement = select(Document).where(Document.workspace_id == workspace_id).order_by(Document.id.desc())
    return list(session.exec(statement).all())
