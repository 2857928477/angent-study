import importlib
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlmodel import Session, select

from backend.app.core.config import Settings
from backend.app.db.database import build_engine, create_db_and_tables
from backend.app.models.document import Document, DocumentStatus
from backend.app.services.bootstrap import bootstrap_initial_data
from backend.app.services.documents import claim_pending_document, create_document_record
from backend.app.services.embeddings import HashEmbeddingProvider
from backend.app.services.extractors import PlainTextExtractor
from backend.app.services.runtime import build_runtime_services
from backend.app.services import ocr as ocr_module
from backend.app.services.ocr import PaddleOcrProvider
from backend.app.services.pipeline import DocumentProcessingPipeline, ProcessingResult
from backend.app.services.vector_index import InMemoryVectorIndex
from backend.app.workers.document_jobs import process_document_job, run_document_job


class StubExtractor:
    def __init__(self, text: str) -> None:
        self.text = text

    def extract(self, path: Path, *, mime_type: str = "") -> str:
        return self.text


class StubOcrProvider:
    def __init__(self, *, text: str = "", pdf_text: str | None = None, error: str | None = None) -> None:
        self.text = text
        self.pdf_text = pdf_text if pdf_text is not None else text
        self.error = error
        self.image_calls = 0
        self.pdf_calls = 0

    def extract_text(self, path: Path) -> str:
        self.image_calls += 1
        if self.error is not None:
            raise RuntimeError(self.error)
        return self.text

    def extract_pdf_text(self, path: Path) -> str:
        self.pdf_calls += 1
        if self.error is not None:
            raise RuntimeError(self.error)
        return self.pdf_text


def _claim_document(session: Session, document_id: int) -> None:
    claimed = claim_pending_document(session, document_id=document_id)
    assert claimed is not None


def test_ocr_module_import_does_not_require_paddleocr_until_engine_is_requested(monkeypatch) -> None:
    sys.modules.pop("backend.app.services.ocr", None)
    real_import = __import__

    def guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "paddleocr":
            raise ImportError("paddleocr unavailable")
        return real_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr("builtins.__import__", guarded_import)

    module = importlib.import_module("backend.app.services.ocr")
    provider = module.PaddleOcrProvider()

    assert provider.language == "ch"


def test_paddle_ocr_provider_uses_textline_orientation_initialization(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class FakePaddleOCR:
        def __init__(self, **kwargs) -> None:
            captured.update(kwargs)

    monkeypatch.setattr(ocr_module, "PaddleOCR", FakePaddleOCR)

    provider = PaddleOcrProvider(language="en")
    provider._get_engine()

    assert captured["lang"] == "en"
    assert captured["use_textline_orientation"] is True
    assert "use_angle_cls" not in captured


def test_paddle_ocr_provider_extract_pdf_text_renders_pages_and_concatenates_output(
    monkeypatch,
    tmp_path: Path,
) -> None:
    events: list[tuple[str, str | int]] = []

    class FakeSavedImage:
        def __init__(self, label: str) -> None:
            self.label = label

        def save(self, path: str) -> None:
            saved_path = Path(path)
            saved_path.write_text(self.label, encoding="utf-8")
            events.append(("save", saved_path.name))

    class FakeBitmap:
        def __init__(self, label: str) -> None:
            self.label = label

        def to_pil(self) -> FakeSavedImage:
            return FakeSavedImage(self.label)

    class FakePage:
        def __init__(self, label: str) -> None:
            self.label = label

        def render(self, *, scale: int = 1) -> FakeBitmap:
            events.append(("render", scale))
            return FakeBitmap(self.label)

    class FakePdfDocument:
        def __init__(self, path: str) -> None:
            self.path = path
            self.closed = False

        def __iter__(self):
            return iter((FakePage("page-1"), FakePage("page-2")))

        def close(self) -> None:
            self.closed = True
            events.append(("close", 1))

    monkeypatch.setattr(
        ocr_module,
        "pypdfium2",
        SimpleNamespace(PdfDocument=FakePdfDocument),
        raising=False,
    )

    def fake_extract_text(self, path: Path) -> str:
        events.append(("ocr", path.name))
        assert path.exists()
        return {"page-1.png": "first page", "page-2.png": "second page"}[path.name]

    monkeypatch.setattr(PaddleOcrProvider, "extract_text", fake_extract_text)

    provider = PaddleOcrProvider()
    result = provider.extract_pdf_text(tmp_path / "scan.pdf")

    assert events == [
        ("render", 2),
        ("save", "page-1.png"),
        ("ocr", "page-1.png"),
        ("render", 2),
        ("save", "page-2.png"),
        ("ocr", "page-2.png"),
        ("close", 1),
    ]
    assert result == "first page\n\nsecond page"


def test_paddle_ocr_provider_extract_pdf_text_closes_pdf_when_ocr_fails(
    monkeypatch,
    tmp_path: Path,
) -> None:
    events: list[tuple[str, str | int]] = []

    class FakeSavedImage:
        def save(self, path: str) -> None:
            saved_path = Path(path)
            saved_path.write_text("page-1", encoding="utf-8")
            events.append(("save", saved_path.name))

    class FakeBitmap:
        def to_pil(self) -> FakeSavedImage:
            return FakeSavedImage()

    class FakePage:
        def render(self, *, scale: int = 1) -> FakeBitmap:
            events.append(("render", scale))
            return FakeBitmap()

    class FakePdfDocument:
        def __init__(self, path: str) -> None:
            self.path = path

        def __iter__(self):
            return iter((FakePage(),))

        def close(self) -> None:
            events.append(("close", 1))

    monkeypatch.setattr(
        ocr_module,
        "pypdfium2",
        SimpleNamespace(PdfDocument=FakePdfDocument),
        raising=False,
    )

    def fake_extract_text(self, path: Path) -> str:
        events.append(("ocr", path.name))
        raise RuntimeError("ocr failed")

    monkeypatch.setattr(PaddleOcrProvider, "extract_text", fake_extract_text)

    provider = PaddleOcrProvider()

    with pytest.raises(RuntimeError, match="ocr failed"):
        provider.extract_pdf_text(tmp_path / "scan.pdf")

    assert events == [
        ("render", 2),
        ("save", "page-1.png"),
        ("ocr", "page-1.png"),
        ("close", 1),
    ]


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
        _claim_document(session, document.id)

    with Session(engine) as session:
        result = pipeline.process_document(session, document_id=document.id, base_dir=settings.data_dir)

    with Session(engine) as session:
        refreshed = session.get(Document, document.id)

    assert result.document_id == document.id
    assert result.chunk_count >= 1
    assert refreshed.status == DocumentStatus.completed
    assert index.search(workspace_id=1, query_embedding=HashEmbeddingProvider(dimension=8).embed_text("overview"))


def test_process_document_job_claims_pending_document_before_running_pipeline(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.txt",
            content=b"claim before pipeline",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )
        document_id = document.id

    class PipelineSpy:
        def __init__(self) -> None:
            self.calls = 0

        def process_document(self, session: Session, *, document_id: int, base_dir: Path):
            self.calls += 1
            claimed = session.get(Document, document_id)
            assert claimed is not None
            assert claimed.status == DocumentStatus.processing
            claimed.status = DocumentStatus.completed
            session.add(claimed)
            session.commit()
            return ProcessingResult(document_id=document_id, chunk_count=0, section_count=0)

    pipeline = PipelineSpy()

    with Session(engine) as session:
        first = process_document_job(
            session,
            pipeline=pipeline,
            document_id=document_id,
            base_dir=settings.data_dir,
        )
        second = process_document_job(
            session,
            pipeline=pipeline,
            document_id=document_id,
            base_dir=settings.data_dir,
        )
        refreshed = session.get(Document, document_id)

    assert first is not None
    assert second is None
    assert pipeline.calls == 1
    assert refreshed is not None
    assert refreshed.status == DocumentStatus.completed


def test_process_document_job_marks_processing_document_failed_when_pipeline_raises(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.txt",
            content=b"Chapter 9\nStale extracted text should be removed",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )
        document.extra_metadata = {
            **document.extra_metadata,
            "extracted_text": "old text",
            "ocr_used": True,
            "ocr_error": None,
        }
        session.add(document)
        session.commit()
        document_id = document.id
        stored_path = settings.data_dir / document.storage_path

    class ExplodingPipeline:
        def process_document(self, session: Session, *, document_id: int, base_dir: Path):
            claimed = session.get(Document, document_id)
            assert claimed is not None
            assert claimed.status == DocumentStatus.processing
            raise RuntimeError("embedding backend offline")

    with Session(engine) as session:
        result = process_document_job(
            session,
            pipeline=ExplodingPipeline(),
            document_id=document_id,
            base_dir=settings.data_dir,
        )
        refreshed = session.get(Document, document_id)

    assert result is None
    assert refreshed is not None
    assert refreshed.status == DocumentStatus.failed
    assert refreshed.extra_metadata["ocr_error"] == "embedding backend offline"
    assert refreshed.extra_metadata["ocr_used"] is False
    assert "extracted_text" not in refreshed.extra_metadata
    assert stored_path.exists()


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
        _claim_document(session, document.id)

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


def test_document_processing_pipeline_keeps_text_pdf_on_text_extraction(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    index = InMemoryVectorIndex()
    ocr_provider = StubOcrProvider(pdf_text="# OCR PDF\nShould not be used")
    pipeline = DocumentProcessingPipeline(
        extractor=StubExtractor("# Native PDF\nEmbedded text layer"),
        embedder=HashEmbeddingProvider(dimension=8),
        vector_index=index,
        ocr_provider=ocr_provider,
    )

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="native.pdf",
            content=b"%PDF-1.7 native",
            base_dir=settings.data_dir,
            mime_type="application/pdf",
        )
        _claim_document(session, document.id)

    with Session(engine) as session:
        pipeline.process_document(session, document_id=document.id, base_dir=settings.data_dir)
        refreshed = session.get(Document, document.id)

    assert refreshed.status == DocumentStatus.completed
    assert refreshed.extra_metadata["ocr_used"] is False
    assert refreshed.extra_metadata["extracted_text"].startswith("# Native PDF")
    assert ocr_provider.pdf_calls == 0


def test_document_processing_pipeline_falls_back_to_ocr_for_scanned_pdf(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    index = InMemoryVectorIndex()
    ocr_provider = StubOcrProvider(pdf_text="# OCR PDF\nScanned study guide")
    pipeline = DocumentProcessingPipeline(
        extractor=StubExtractor(""),
        embedder=HashEmbeddingProvider(dimension=8),
        vector_index=index,
        ocr_provider=ocr_provider,
    )

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="scan.pdf",
            content=b"%PDF-1.7 scanned",
            base_dir=settings.data_dir,
            mime_type="application/pdf",
        )
        _claim_document(session, document.id)

    with Session(engine) as session:
        result = pipeline.process_document(session, document_id=document.id, base_dir=settings.data_dir)
        refreshed = session.get(Document, document.id)

    assert result.chunk_count >= 1
    assert refreshed.status == DocumentStatus.completed
    assert refreshed.extra_metadata["ocr_used"] is True
    assert refreshed.extra_metadata["ocr_error"] is None
    assert refreshed.extra_metadata["extracted_text"].startswith("# OCR PDF")
    assert ocr_provider.pdf_calls == 1


def test_document_processing_pipeline_marks_failed_when_scanned_pdf_ocr_errors(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    index = InMemoryVectorIndex()
    pipeline = DocumentProcessingPipeline(
        extractor=StubExtractor(""),
        embedder=HashEmbeddingProvider(dimension=8),
        vector_index=index,
        ocr_provider=StubOcrProvider(error="pdf ocr failed"),
    )

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="scan.pdf",
            content=b"%PDF-1.7 scanned",
            base_dir=settings.data_dir,
            mime_type="application/pdf",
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
    assert refreshed.extra_metadata["ocr_error"] == "pdf ocr failed"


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


def test_document_processing_pipeline_marks_failed_and_clears_chunks_when_storage_file_is_missing(
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    embedder = HashEmbeddingProvider(dimension=8)
    index = InMemoryVectorIndex()
    pipeline = DocumentProcessingPipeline(
        extractor=PlainTextExtractor(),
        embedder=embedder,
        vector_index=index,
    )

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.txt",
            content=b"Chapter 4\nStorage failures should not leave stale chunks",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )
        _claim_document(session, document.id)

    with Session(engine) as session:
        pipeline.process_document(session, document_id=document.id, base_dir=settings.data_dir)
        refreshed = session.get(Document, document.id)

    storage_path = settings.data_dir / refreshed.storage_path
    storage_path.unlink()

    with Session(engine) as session:
        retried = session.get(Document, document.id)
        assert retried is not None
        retried.status = DocumentStatus.pending
        session.add(retried)
        session.commit()
        _claim_document(session, document.id)
        result = pipeline.process_document(session, document_id=document.id, base_dir=settings.data_dir)
        failed_document = session.get(Document, document.id)

    assert result.chunk_count == 0
    assert failed_document.status == DocumentStatus.failed
    assert failed_document.extra_metadata["ocr_used"] is False
    assert "notes.txt" in failed_document.extra_metadata["ocr_error"]
    assert "extracted_text" not in failed_document.extra_metadata
    assert index.search(workspace_id=1, query_embedding=embedder.embed_text("stale chunks")) == []


def test_run_document_job_processes_pending_document_with_fresh_session(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    services = build_runtime_services(settings)

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.txt",
            content=b"Chapter 3\nBackground workers matter",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )

    run_document_job(
        engine,
        services=services,
        document_id=document.id,
        base_dir=settings.data_dir,
    )

    with Session(engine) as session:
        refreshed = session.get(Document, document.id)

    assert refreshed.status == DocumentStatus.completed
    assert refreshed.extra_metadata["extracted_text"].startswith("Chapter 3")


def test_run_document_job_marks_processing_document_failed_when_pipeline_raises(
    monkeypatch,
    tmp_path: Path,
) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    services = build_runtime_services(settings)

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.txt",
            content=b"Chapter 10\nFresh session fallback",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )
        document_id = document.id

    def raise_after_claim(self, session: Session, *, document_id: int, base_dir: Path):
        claimed = session.get(Document, document_id)
        assert claimed is not None
        assert claimed.status == DocumentStatus.processing
        raise RuntimeError("vector index unavailable")

    monkeypatch.setattr(DocumentProcessingPipeline, "process_document", raise_after_claim)

    result = run_document_job(
        engine,
        services=services,
        document_id=document_id,
        base_dir=settings.data_dir,
    )

    with Session(engine) as session:
        refreshed = session.get(Document, document_id)

    assert result is None
    assert refreshed is not None
    assert refreshed.status == DocumentStatus.failed
    assert refreshed.extra_metadata["ocr_error"] == "vector index unavailable"
    assert refreshed.extra_metadata["ocr_used"] is False
    assert "extracted_text" not in refreshed.extra_metadata


@pytest.mark.parametrize(
    "status",
    [DocumentStatus.processing, DocumentStatus.completed, DocumentStatus.failed],
)
def test_process_document_job_skips_non_pending_documents(tmp_path: Path, status: DocumentStatus) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    document_id: int | None = None

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.txt",
            content=b"Chapter 6\nStale jobs should be ignored",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )
        document.status = status
        session.add(document)
        session.commit()
        document_id = document.id

    class PipelineSpy:
        def __init__(self) -> None:
            self.called = False

        def process_document(self, session: Session, *, document_id: int, base_dir: Path):
            self.called = True
            raise AssertionError("stale document job should not run the pipeline")

    pipeline = PipelineSpy()

    with Session(engine) as session:
        result = process_document_job(
            session,
            pipeline=pipeline,
            document_id=document_id,
            base_dir=settings.data_dir,
        )
        refreshed = session.get(Document, document_id)

    assert result is None
    assert pipeline.called is False
    assert refreshed is not None
    assert refreshed.status == status
    assert "extracted_text" not in refreshed.extra_metadata


def test_run_document_job_skips_completed_document_with_fresh_session(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    services = build_runtime_services(settings)
    document_id: int | None = None

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.txt",
            content=b"Chapter 7\nCompleted jobs should not rerun",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )
        document.status = DocumentStatus.completed
        session.add(document)
        session.commit()
        document_id = document.id

    result = run_document_job(
        engine,
        services=services,
        document_id=document_id,
        base_dir=settings.data_dir,
    )

    with Session(engine) as session:
        refreshed = session.get(Document, document_id)

    assert result is None
    assert refreshed is not None
    assert refreshed.status == DocumentStatus.completed
    assert "extracted_text" not in refreshed.extra_metadata


def test_run_document_job_skips_missing_document_with_fresh_session(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path)
    engine = build_engine(settings)
    create_db_and_tables(engine)
    services = build_runtime_services(settings)

    with Session(engine) as session:
        bootstrap_initial_data(session, settings)
        document = create_document_record(
            session,
            workspace_id=1,
            owner_user_id=1,
            filename="notes.txt",
            content=b"Chapter 5\nQueued jobs should skip deleted documents",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )
        session.delete(document)
        session.commit()

    result = run_document_job(
        engine,
        services=services,
        document_id=document.id,
        base_dir=settings.data_dir,
    )

    assert result is None
