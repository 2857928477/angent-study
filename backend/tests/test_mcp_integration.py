from pathlib import Path

from sqlmodel import Session

from backend.app.core.config import Settings
from backend.app.db.database import build_engine, create_db_and_tables
from backend.app.services.bootstrap import bootstrap_initial_data
from backend.app.services.documents import list_documents
from backend.app.services.documents import create_document_record
from backend.app.models.document import Document
from backend.app.models.document import DocumentStatus
from backend.app.models.workspace import Workspace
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


def test_scan_import_documents_imports_supported_files_into_workspace(tmp_path: Path) -> None:
    source_root = tmp_path / "incoming"
    source_root.mkdir(parents=True)
    (source_root / "notes.md").write_text(
        "# Chapter 5\nChroma persistence keeps retrieval stable.",
        encoding="utf-8",
    )
    (source_root / "ignore.bin").write_bytes(b"\x00\x01")

    data_dir = tmp_path / "app-data"
    settings = Settings(data_dir=data_dir)
    engine = build_engine(settings)
    create_db_and_tables(engine)

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)

    result = scan_import_documents(
        {
            "root": str(source_root),
            "workspace_id": 1,
            "data_dir": str(settings.data_dir),
        }
    )

    with Session(engine) as session:
        documents = list_documents(session, workspace_id=1)

    restarted_services = build_runtime_services(settings)
    search_results = restarted_services.vector_index.search(
        workspace_id=1,
        query_embedding=restarted_services.embedder.embed_text("persistence"),
        top_k=3,
    )
    restarted_services.close()

    assert result["imported_count"] == 1
    assert result["duplicate_count"] == 0
    assert result["skipped_count"] == 1
    assert result["documents"][0]["filename"] == "notes.md"
    assert len(documents) == 1
    assert documents[0].filename == "notes.md"
    assert search_results
    assert search_results[0].document_id == documents[0].id


def test_scan_import_documents_reports_duplicates_without_creating_new_documents(tmp_path: Path) -> None:
    source_root = tmp_path / "incoming"
    source_root.mkdir(parents=True)
    (source_root / "notes.txt").write_text("retrieval notes", encoding="utf-8")

    data_dir = tmp_path / "app-data"
    settings = Settings(data_dir=data_dir)
    engine = build_engine(settings)
    create_db_and_tables(engine)

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)

    first = scan_import_documents(
        {
            "root": str(source_root),
            "workspace_id": 1,
            "data_dir": str(settings.data_dir),
        }
    )
    second = scan_import_documents(
        {
            "root": str(source_root),
            "workspace_id": 1,
            "data_dir": str(settings.data_dir),
        }
    )

    with Session(engine) as session:
        documents = list_documents(session, workspace_id=1)

    assert first["imported_count"] == 1
    assert second["imported_count"] == 0
    assert second["duplicate_count"] == 1
    assert second["documents"][0]["status"] == "completed"
    assert len(documents) == 1


def test_scan_import_documents_does_not_rerun_pending_refresh_jobs(tmp_path: Path, monkeypatch) -> None:
    source_root = tmp_path / "incoming"
    source_root.mkdir(parents=True)
    (source_root / "notes.txt").write_text("updated retrieval notes", encoding="utf-8")

    data_dir = tmp_path / "app-data"
    settings = Settings(data_dir=data_dir)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    calls: list[int] = []

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.txt",
            content=b"original retrieval notes",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )
        document.status = DocumentStatus.pending
        session.add(document)
        session.commit()
        document_id = document.id

    def fake_run_document_job(*args, **kwargs):
        calls.append(kwargs["document_id"])

    monkeypatch.setattr("backend.app.mcp_tools.run_document_job", fake_run_document_job)

    result = scan_import_documents(
        {
            "root": str(source_root),
            "workspace_id": 1,
            "data_dir": str(settings.data_dir),
        }
    )

    assert result["updated_count"] == 1
    assert result["documents"][0]["id"] == document_id
    assert calls == []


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


def test_locate_document_excerpt_rejects_non_completed_documents(tmp_path: Path) -> None:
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
        document_id = document.id
        stored = session.get(Document, document.id)
        assert stored is not None
        stored.status = DocumentStatus.pending
        session.add(stored)
        session.commit()

    result = locate_document_excerpt(
        {
            "document_id": document_id,
            "query": "retrieval",
            "workspace_id": 1,
            "data_dir": str(settings.data_dir),
            "vector_index": services.vector_index,
            "embedder": services.embedder,
        }
    )

    assert result["document_id"] == document_id
    assert result["matched"] is False
    assert result["excerpt"] == ""


def test_locate_document_excerpt_rejects_deleted_documents_with_persisted_chunks(tmp_path: Path) -> None:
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
            content=b"# Chapter 6\nPersisted chunks must not outlive deleted documents.",
            base_dir=settings.data_dir,
            mime_type="text/markdown",
        )
        process_document_job(
            session,
            pipeline=pipeline,
            document_id=document.id,
            base_dir=settings.data_dir,
        )
        document_id = document.id
        stored = session.get(Document, document_id)
        assert stored is not None
        session.delete(stored)
        session.commit()

    services.close()
    restarted_services = build_runtime_services(settings)
    result = locate_document_excerpt(
        {
            "document_id": document_id,
            "query": "persisted chunks",
            "workspace_id": 1,
            "data_dir": str(settings.data_dir),
            "vector_index": restarted_services.vector_index,
            "embedder": restarted_services.embedder,
        }
    )
    restarted_services.close()

    assert result["document_id"] == document_id
    assert result["matched"] is False
    assert result["excerpt"] == ""
    assert result["location"]["storage_path"] == ""


def test_locate_document_excerpt_does_not_leak_cross_workspace_document_paths(tmp_path: Path) -> None:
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
        second_workspace = Workspace(name="Workspace 2", owner_user_id=1)
        session.add(second_workspace)
        session.commit()
        session.refresh(second_workspace)

        workspace_one_document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="workspace-one.md",
            content=b"# Chapter 7\nWorkspace one retrieval notes.",
            base_dir=settings.data_dir,
            mime_type="text/markdown",
        )
        process_document_job(
            session,
            pipeline=pipeline,
            document_id=workspace_one_document.id,
            base_dir=settings.data_dir,
        )

        workspace_two_document = create_document_record(
            session,
            workspace_id=second_workspace.id,
            owner_user_id=1,
            filename="workspace-two.md",
            content=b"# Chapter 8\nWorkspace two private notes.",
            base_dir=settings.data_dir,
            mime_type="text/markdown",
        )
        process_document_job(
            session,
            pipeline=pipeline,
            document_id=workspace_two_document.id,
            base_dir=settings.data_dir,
        )

    result = locate_document_excerpt(
        {
            "document_id": workspace_two_document.id,
            "query": "retrieval",
            "workspace_id": 1,
            "data_dir": str(settings.data_dir),
            "vector_index": services.vector_index,
            "embedder": services.embedder,
        }
    )
    services.close()

    assert result["document_id"] == workspace_two_document.id
    assert result["matched"] is False
    assert result["excerpt"] == ""
    assert result["location"]["storage_path"] == ""
