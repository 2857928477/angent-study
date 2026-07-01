from pathlib import Path

from sqlmodel import Session, select

from backend.app.core.config import Settings
from backend.app.db.database import build_engine, create_db_and_tables
from backend.app.models.document import Document, DocumentStatus
from backend.app.services.bootstrap import bootstrap_initial_data
from backend.app.services.documents import create_document_record
from backend.app.services.embeddings import HashEmbeddingProvider
from backend.app.services.extractors import PlainTextExtractor
from backend.app.services.pipeline import DocumentProcessingPipeline
from backend.app.services.vector_index import InMemoryVectorIndex
from backend.app.workers.document_jobs import process_document_job


class StubOcrProvider:
    def __init__(self, *, text: str = "", error: str | None = None) -> None:
        self.text = text
        self.error = error

    def extract_text(self, path: Path) -> str:
        if self.error is not None:
            raise RuntimeError(self.error)
        return self.text


def test_document_processing_pipeline_completes_text_document(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    index = InMemoryVectorIndex()
    pipeline = DocumentProcessingPipeline(
        extractor=PlainTextExtractor(),
        embedder=HashEmbeddingProvider(dimension=8),
        vector_index=index,
    )

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.txt",
            content=b"# Chapter 1\nLearning assistant overview",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )

    with Session(engine) as session:
        result = pipeline.process_document(session, document_id=document.id, base_dir=settings.data_dir)

    with Session(engine) as session:
        refreshed = session.get(Document, document.id)

    assert result.document_id == document.id
    assert result.chunk_count >= 1
    assert refreshed.status == DocumentStatus.completed
    assert index.search(workspace_id=1, query_embedding=HashEmbeddingProvider(dimension=8).embed_text("overview"))


def test_document_processing_pipeline_uses_ocr_for_image_documents(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    index = InMemoryVectorIndex()
    pipeline = DocumentProcessingPipeline(
        extractor=PlainTextExtractor(),
        embedder=HashEmbeddingProvider(dimension=8),
        vector_index=index,
        ocr_provider=StubOcrProvider(text="# OCR Note\nVisual study guide"),
    )

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="scan.png",
            content=b"\x89PNG\r\n\x1a\nfakepng",
            base_dir=settings.data_dir,
            mime_type="image/png",
        )

    with Session(engine) as session:
        result = pipeline.process_document(session, document_id=document.id, base_dir=settings.data_dir)
        refreshed = session.get(Document, document.id)

    assert result.chunk_count >= 1
    assert refreshed.status == DocumentStatus.completed
    assert refreshed.extra_metadata["ocr_used"] is True
    assert refreshed.extra_metadata["ocr_error"] is None
    assert index.search(
        workspace_id=1,
        query_embedding=HashEmbeddingProvider(dimension=8).embed_text("visual study"),
    )


def test_document_processing_pipeline_marks_failed_when_ocr_errors(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    index = InMemoryVectorIndex()
    pipeline = DocumentProcessingPipeline(
        extractor=PlainTextExtractor(),
        embedder=HashEmbeddingProvider(dimension=8),
        vector_index=index,
        ocr_provider=StubOcrProvider(error="ocr failed"),
    )

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="broken.png",
            content=b"\x89PNG\r\n\x1a\nbroken",
            base_dir=settings.data_dir,
            mime_type="image/png",
        )

    with Session(engine) as session:
        process_document_job(
            session,
            pipeline=pipeline,
            document_id=document.id,
            base_dir=settings.data_dir,
        )
        refreshed = session.get(Document, document.id)

    assert refreshed.status == DocumentStatus.failed
    assert refreshed.extra_metadata["ocr_used"] is True
    assert refreshed.extra_metadata["ocr_error"] == "ocr failed"
