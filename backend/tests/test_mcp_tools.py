from pathlib import Path

from sqlmodel import Session

from backend.app.core.config import Settings
from backend.app.db.database import build_engine, create_db_and_tables
from backend.app.mcp_tools import locate_document_excerpt, scan_import_documents
from backend.app.models.document import DocumentStatus
from backend.app.services.bootstrap import bootstrap_initial_data
from backend.app.services.documents import create_document_record
from backend.app.services.embeddings import HashEmbeddingProvider
from backend.app.services.vector_index import InMemoryVectorIndex, VectorChunk


class ForbiddenEmbeddingProvider:
    def embed_text(self, text: str) -> list[float]:
        raise AssertionError("invalid document should skip embedding")


class ForbiddenVectorIndex:
    def search(self, **kwargs) -> list:
        raise AssertionError("invalid document should skip vector search")


def test_scan_import_documents_tool_returns_summary() -> None:
    result = scan_import_documents({"root": "data"})

    assert "scanned" in result["status"]


def test_locate_document_excerpt_tool_returns_located_excerpt(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    embedder = HashEmbeddingProvider()
    vector_index = InMemoryVectorIndex()

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.md",
            content=b"# Chapter 3\nChapter 3 focuses on retrieval practice for exam prep.",
            base_dir=settings.data_dir,
            mime_type="text/markdown",
        )
        document.status = DocumentStatus.completed
        document.extra_metadata = {
            "extracted_text": "# Chapter 3\nChapter 3 focuses on retrieval practice for exam prep."
        }
        session.add(document)
        session.commit()
        session.refresh(document)

    vector_index.upsert_chunks(
        workspace_id=1,
        chunks=[
            VectorChunk(
                chunk_id="chunk-1",
                workspace_id=1,
                document_id=document.id,
                text="Chapter 3 focuses on retrieval practice for exam prep.",
                embedding=embedder.embed_text("Chapter 3 focuses on retrieval practice for exam prep."),
                metadata={"document_path": document.storage_path},
            )
        ],
    )

    result = locate_document_excerpt(
        {
            "document_id": document.id,
            "workspace_id": 1,
            "query": "chapter 3",
            "vector_index": vector_index,
            "embedder": embedder,
            "data_dir": str(settings.data_dir),
        }
    )

    assert result["document_id"] == document.id
    assert result["query"] == "chapter 3"
    assert result["matched"] is True
    assert "retrieval practice" in result["excerpt"].lower()
    assert result["location"]["storage_path"].endswith("notes.md")
    assert result["location"]["section_heading"] == "Chapter 3"


def test_locate_document_excerpt_tool_without_data_dir_rejects_unvalidated_chunks(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    settings = Settings(data_dir=Path("data"))
    engine = build_engine(settings)
    create_db_and_tables(engine)

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)

    embedder = HashEmbeddingProvider()
    vector_index = InMemoryVectorIndex()
    vector_index.upsert_chunks(
        workspace_id=1,
        chunks=[
            VectorChunk(
                chunk_id="chunk-1",
                workspace_id=1,
                document_id=7,
                text="Chapter 3 focuses on retrieval practice for exam prep.",
                embedding=embedder.embed_text("Chapter 3 focuses on retrieval practice for exam prep."),
                metadata={"document_path": "workspaces/1/documents/7/original/notes.md"},
            )
        ],
    )

    result = locate_document_excerpt(
        {
            "document_id": 7,
            "workspace_id": 1,
            "query": "chapter 3",
            "vector_index": vector_index,
            "embedder": embedder,
        }
    )

    assert result["document_id"] == 7
    assert result["matched"] is False
    assert result["excerpt"] == ""
    assert result["location"]["storage_path"] == ""


def test_locate_document_excerpt_closes_built_runtime_services(tmp_path: Path, monkeypatch) -> None:
    class FakeServices:
        def __init__(self) -> None:
            self.vector_index = object()
            self.embedder = object()
            self.closed = False

        def close(self) -> None:
            self.closed = True

    fake_services = FakeServices()

    def fake_build_runtime_services(_settings):
        return fake_services

    def fake_locate_best_excerpt(**kwargs):
        assert kwargs["vector_index"] is fake_services.vector_index
        assert kwargs["embedder"] is fake_services.embedder
        return {
            "document_id": kwargs["document_id"],
            "query": kwargs["query"],
            "matched": False,
            "excerpt": "",
            "location": {
                "storage_path": "",
                "section_heading": "",
                "section_index": None,
            },
        }

    monkeypatch.setattr("backend.app.mcp_tools.build_runtime_services", fake_build_runtime_services)
    monkeypatch.setattr("backend.app.mcp_tools.locate_best_excerpt", fake_locate_best_excerpt)

    result = locate_document_excerpt(
        {
            "document_id": 11,
            "workspace_id": 1,
            "query": "retrieval",
            "data_dir": str(tmp_path),
        }
    )

    assert result["document_id"] == 11
    assert result["matched"] is False
    assert fake_services.closed is True


def test_locate_document_excerpt_skips_retrieval_for_missing_document(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)

    result = locate_document_excerpt(
        {
            "document_id": 999,
            "workspace_id": 1,
            "query": "retrieval",
            "vector_index": ForbiddenVectorIndex(),
            "embedder": ForbiddenEmbeddingProvider(),
            "data_dir": str(settings.data_dir),
        }
    )

    assert result["document_id"] == 999
    assert result["matched"] is False
    assert result["excerpt"] == ""
    assert result["location"]["storage_path"] == ""
