from pathlib import Path

from sqlmodel import Session

from backend.app.core.config import Settings
from backend.app.db.database import build_engine, create_db_and_tables
from backend.app.services.bootstrap import bootstrap_initial_data
from backend.app.services.documents import create_document_record
from backend.app.services.pipeline import DocumentProcessingPipeline
from backend.app.services.runtime import build_runtime_services
from backend.app.workers.document_jobs import process_document_job
from backend.app.mcp_tools import locate_document_excerpt, scan_import_documents


def test_scan_import_documents_lists_workspace_files(tmp_path: Path) -> None:
    root = tmp_path / "storage"
    nested = root / "workspaces" / "1" / "documents" / "2" / "original"
    nested.mkdir(parents=True)
    (nested / "notes.txt").write_text("hello", encoding="utf-8")

    result = scan_import_documents({"root": str(root)})

    assert result["count"] == 1
    assert result["files"][0].endswith("notes.txt")


def test_locate_document_excerpt_returns_real_chunk_context(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    services = build_runtime_services(settings)
    pipeline = DocumentProcessingPipeline(
        extractor=services.extractor,
        embedder=services.embedder,
        vector_index=services.vector_index,
    )

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            content=b"# Chapter 2\nEmbedding retrieval is important for study assistants.",
            base_dir=settings.data_dir,
            mime_type="text/markdown",
        )
        process_document_job(
            session,
            pipeline=pipeline,
            document_id=document.id,
            base_dir=settings.data_dir,
        )

    result = locate_document_excerpt(
        {
            "document_id": document.id,
            "query": "retrieval",
            "workspace_id": 1,
            "data_dir": str(settings.data_dir),
            "vector_index": services.vector_index,
            "embedder": services.embedder,
        }
    )

    assert result["document_id"] == document.id
    assert result["matched"] is True
    assert "retrieval" in result["excerpt"].lower()
    assert result["location"]["storage_path"].endswith("notes.md")
    assert result["location"]["section_heading"] == "Chapter 2"
