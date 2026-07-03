from __future__ import annotations

from pathlib import Path

from backend.app.core.config import Settings
from backend.app.db.database import build_engine, create_db_and_tables
from backend.app.services.runtime import build_runtime_services
from backend.app.services.search_service import locate_best_excerpt, scan_storage_files
from sqlmodel import Session


def scan_import_documents(arguments: dict) -> dict:
    root = Path(arguments.get("root", "data"))
    return scan_storage_files(root)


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
