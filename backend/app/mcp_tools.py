from __future__ import annotations

import mimetypes
from pathlib import Path

from backend.app.core.config import Settings
from backend.app.db.database import build_engine, create_db_and_tables
from backend.app.models.document import Document
from backend.app.models.workspace import Workspace
from backend.app.services.documents import calculate_file_hash
from backend.app.services.documents import create_document_record_with_outcome
from backend.app.services.extractors import IMAGE_EXTENSIONS
from backend.app.services.ingestion import classify_document_kind
from backend.app.services.runtime import build_runtime_services
from backend.app.services.search_service import locate_best_excerpt, scan_storage_files
from backend.app.workers.document_jobs import run_document_job
from sqlmodel import Session
from sqlmodel import select


SUPPORTED_IMPORT_SUFFIXES = {".pdf", ".docx", ".txt", ".md", *IMAGE_EXTENSIONS}


def scan_import_documents(arguments: dict) -> dict:
    root = Path(arguments.get("root", "data"))
    workspace_id = arguments.get("workspace_id")
    if workspace_id is None:
        return scan_storage_files(root)

    data_dir = Path(arguments.get("data_dir", "data"))
    settings = Settings(data_dir=data_dir)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    services = build_runtime_services(settings)

    try:
        return _scan_and_import_documents(
            root=root,
            workspace_id=int(workspace_id),
            settings=settings,
            engine=engine,
            services=services,
        )
    finally:
        services.close()


def locate_document_excerpt(arguments: dict) -> dict:
    document_id = int(arguments["document_id"])
    workspace_id = int(arguments["workspace_id"])
    query = str(arguments["query"])
    vector_index = arguments.get("vector_index")
    embedder = arguments.get("embedder")
    data_dir = Path(arguments.get("data_dir", "data"))

    if vector_index is not None and embedder is not None:
        if "data_dir" not in arguments:
            return locate_best_excerpt(
                session=None,
                workspace_id=workspace_id,
                document_id=document_id,
                query=query,
                vector_index=vector_index,
                embedder=embedder,
                base_dir=None,
            )
        settings = Settings(data_dir=data_dir)
        engine = build_engine(settings)
        create_db_and_tables(engine)
        with Session(engine) as session:
            return locate_best_excerpt(
                session=session,
                workspace_id=workspace_id,
                document_id=document_id,
                query=query,
                vector_index=vector_index,
                embedder=embedder,
                base_dir=settings.data_dir,
            )

    settings = Settings(data_dir=data_dir)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    services = build_runtime_services(settings)
    with Session(engine) as session:
        return locate_best_excerpt(
            session=session,
            workspace_id=workspace_id,
            document_id=document_id,
            query=query,
            vector_index=services.vector_index,
            embedder=services.embedder,
            base_dir=settings.data_dir,
        )


def _scan_and_import_documents(*, root: Path, workspace_id: int, settings: Settings, engine, services) -> dict:
    source_files = sorted(path for path in root.rglob("*") if path.is_file())
    imported_ids: list[int] = []
    imported_count = 0
    updated_count = 0
    duplicate_count = 0
    skipped_count = 0

    with Session(engine) as session:
        workspace = session.get(Workspace, workspace_id)
        if workspace is None:
            raise ValueError(f"Workspace {workspace_id} not found")

        for source_path in source_files:
            if source_path.suffix.lower() not in SUPPORTED_IMPORT_SUFFIXES:
                skipped_count += 1
                continue

            content = source_path.read_bytes()
            mime_type, _ = mimetypes.guess_type(source_path.name)
            document_kind = classify_document_kind(
                source_path.name,
                content,
                mime_type=mime_type or "",
            )
            if document_kind == "unknown":
                skipped_count += 1
                continue

            existing_by_hash = session.exec(
                select(Document).where(
                    Document.workspace_id == workspace.id,
                    Document.file_hash == calculate_file_hash(content),
                )
            ).first()
            if existing_by_hash is not None:
                duplicate_count += 1
                imported_ids.append(existing_by_hash.id)
                continue

            existing_by_name = session.exec(
                select(Document).where(
                    Document.workspace_id == workspace.id,
                    Document.filename == source_path.name,
                )
            ).first()

            result = create_document_record_with_outcome(
                session,
                workspace_id=workspace.id,
                owner_user_id=workspace.owner_user_id,
                filename=source_path.name,
                content=content,
                base_dir=settings.data_dir,
                mime_type=mime_type or "",
            )
            document = result.document
            imported_ids.append(document.id)
            if existing_by_name is None:
                imported_count += 1
            else:
                updated_count += 1

            if result.should_enqueue:
                run_document_job(
                    engine,
                    services=services,
                    document_id=document.id,
                    base_dir=settings.data_dir,
                )

    with Session(engine) as session:
        imported_documents = [session.get(Document, document_id) for document_id in imported_ids]

    documents_payload = [
        {
            "id": document.id,
            "filename": document.filename,
            "status": document.status.value if hasattr(document.status, "value") else str(document.status),
            "storage_path": document.storage_path,
        }
        for document in imported_documents
        if document is not None
    ]

    return {
        "status": f"imported {imported_count} documents from {len(source_files)} scanned files",
        "root": str(root),
        "workspace_id": workspace_id,
        "scanned_count": len(source_files),
        "imported_count": imported_count,
        "updated_count": updated_count,
        "duplicate_count": duplicate_count,
        "skipped_count": skipped_count,
        "documents": documents_payload,
    }
