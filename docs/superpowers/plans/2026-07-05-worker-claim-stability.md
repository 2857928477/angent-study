# Worker Claim Stability Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make document background jobs claim a `pending` document exactly once so duplicate worker triggers cannot process the same document twice.

**Architecture:** Keep the existing FastAPI background-task flow and current document status enum, but move the `pending -> processing` transition into an atomic claim helper in the document service layer. `document_jobs` will claim before calling the pipeline, and the pipeline will assume the document has already been claimed instead of setting `processing` itself.

**Tech Stack:** Python, FastAPI, SQLModel/SQLAlchemy, SQLite, pytest

---

## File Structure

- `backend/app/services/documents.py`
  Responsibility: own document state transitions such as refresh, reindex, and the new atomic pending-job claim helper.
- `backend/app/workers/document_jobs.py`
  Responsibility: open fresh sessions, claim queued jobs, skip stale jobs, and call the ingestion pipeline only after a successful claim.
- `backend/app/services/pipeline.py`
  Responsibility: process an already-claimed document through extraction, OCR, chunking, indexing, and final status writeback.
- `backend/tests/test_document_service.py`
  Responsibility: service-layer tests for document record and state transition helpers.
- `backend/tests/test_pipeline_worker.py`
  Responsibility: worker/pipeline behavior tests, including fresh-session runs, stale-job skipping, and duplicate-trigger protection.
- `backend/tests/test_documents_api.py`
  Responsibility: API regressions for upload, rename, and reindex caller behavior.

### Task 1: Add an Atomic Pending-Document Claim Helper

**Files:**
- Modify: `backend/tests/test_document_service.py`
- Modify: `backend/app/services/documents.py`

- [ ] **Step 1: Write the failing tests**

```python
from pathlib import Path

from sqlmodel import Session, select

from backend.app.core.config import Settings
from backend.app.db.database import build_engine, create_db_and_tables
from backend.app.models.document import Document, DocumentStatus
from backend.app.services.bootstrap import bootstrap_initial_data
from backend.app.services.documents import claim_pending_document, create_document_record


def test_claim_pending_document_transitions_document_once(tmp_path: Path) -> None:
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
            content=b"claim me once",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )

        claimed = claim_pending_document(session, document_id=document.id)
        claimed_again = claim_pending_document(session, document_id=document.id)
        refreshed = session.get(Document, document.id)

        assert claimed is not None
        assert claimed.status == DocumentStatus.processing
        assert claimed_again is None
        assert refreshed is not None
        assert refreshed.status == DocumentStatus.processing


def test_claim_pending_document_returns_none_for_missing_or_non_pending_document(tmp_path: Path) -> None:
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
            content=b"already completed",
            base_dir=settings.data_dir,
            mime_type="text/plain",
        )
        document.status = DocumentStatus.completed
        session.add(document)
        session.commit()

        missing = claim_pending_document(session, document_id=999)
        completed = claim_pending_document(session, document_id=document.id)

        assert missing is None
        assert completed is None
```

- [ ] **Step 2: Run the targeted tests to verify they fail**

Run: `python -m pytest backend/tests/test_document_service.py -q`
Expected: FAIL with `ImportError` or `NameError` because `claim_pending_document` does not exist yet.

- [ ] **Step 3: Write the minimal implementation**

```python
from sqlalchemy import update
from sqlmodel import Session, select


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
    )
    session.commit()
    if result.rowcount != 1:
        return None
    claimed = session.get(Document, document_id)
    if claimed is None:
        return None
    session.refresh(claimed)
    return claimed
```

- [ ] **Step 4: Run the targeted tests to verify they pass**

Run: `python -m pytest backend/tests/test_document_service.py -q`
Expected: PASS, proving only the first claim succeeds and stale claims return `None`.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/documents.py backend/tests/test_document_service.py
git commit -m "feat: add atomic document job claim helper"
```

### Task 2: Move Processing Ownership to the Worker Claim Flow

**Files:**
- Modify: `backend/tests/test_pipeline_worker.py`
- Modify: `backend/app/workers/document_jobs.py`
- Modify: `backend/app/services/pipeline.py`
- Modify: `backend/app/services/documents.py`

- [ ] **Step 1: Write the failing tests**

```python
from backend.app.services.documents import claim_pending_document, create_document_record
from backend.app.services.pipeline import DocumentProcessingPipeline, ProcessingResult


def _claim_document(session: Session, document_id: int) -> None:
    claimed = claim_pending_document(session, document_id=document_id)
    assert claimed is not None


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
```

- [ ] **Step 2: Run the targeted tests to verify they fail**

Run: `python -m pytest backend/tests/test_pipeline_worker.py -q`
Expected: FAIL because `process_document_job()` still only reads status directly and `DocumentProcessingPipeline.process_document()` still owns the `pending -> processing` transition.

- [ ] **Step 3: Write the minimal implementation**

```python
from backend.app.services.documents import claim_pending_document


def process_document_job(
    session: Session,
    *,
    pipeline: DocumentProcessingPipeline,
    document_id: int,
    base_dir: Path,
):
    claimed_document = claim_pending_document(session, document_id=document_id)
    if claimed_document is None:
        return None
    return pipeline.process_document(session, document_id=document_id, base_dir=base_dir)
```

```python
class DocumentProcessingPipeline:
    def process_document(self, session: Session, *, document_id: int, base_dir: Path) -> ProcessingResult:
        document = session.get(Document, document_id)
        if document is None:
            raise ValueError(f"Document {document_id} not found")
        if document.status is not DocumentStatus.processing:
            raise ValueError(f"Document {document_id} must be claimed before processing")

        file_path = base_dir / document.storage_path
        self.vector_index.delete_document(workspace_id=document.workspace_id, document_id=document.id)

        try:
            file_bytes = file_path.read_bytes()
            document_kind = classify_document_kind(document.filename, file_bytes, mime_type=document.mime_type)
            extracted = self._extract_document_text(
                file_path,
                mime_type=document.mime_type,
                document_kind=document_kind,
            )
            text = extracted.text
        except Exception as exc:
            metadata = dict(document.extra_metadata)
            metadata.pop("extracted_text", None)
            metadata["ocr_used"] = bool(getattr(exc, "used_ocr", False))
            metadata["ocr_error"] = str(exc)
            document.extra_metadata = metadata
            document.status = DocumentStatus.failed
            session.add(document)
            session.commit()
            return ProcessingResult(document_id=document.id, chunk_count=0, section_count=0)

        ingestion = build_ingestion_result(document.storage_path, text)
        chunks: list[VectorChunk] = []
        for index, chunk_text in enumerate(ingestion.chunks):
            chunks.append(
                VectorChunk(
                    chunk_id=f"{document.id}:{index}",
                    document_id=document.id,
                    workspace_id=document.workspace_id,
                    text=chunk_text,
                    embedding=self.embedder.embed_text(chunk_text),
                    metadata={"document_path": document.storage_path},
                )
            )

        self.vector_index.upsert_chunks(workspace_id=document.workspace_id, chunks=chunks)
        metadata = dict(document.extra_metadata)
        metadata["ocr_used"] = extracted.used_ocr
        metadata["ocr_error"] = None
        metadata["extracted_text"] = text
        document.extra_metadata = metadata
        document.status = DocumentStatus.completed
        session.add(document)
        session.commit()
        return ProcessingResult(
            document_id=document.id,
            chunk_count=len(chunks),
            section_count=len(ingestion.sections),
        )
```

Also update every direct pipeline test in `backend/tests/test_pipeline_worker.py` so it claims the document before calling `pipeline.process_document(...)`. Use the `_claim_document(...)` helper in each of these tests:

- `test_document_processing_pipeline_completes_text_document`
- `test_document_processing_pipeline_uses_ocr_for_image_documents`
- `test_document_processing_pipeline_keeps_text_pdf_on_text_extraction`
- `test_document_processing_pipeline_falls_back_to_ocr_for_scanned_pdf`
- `test_document_processing_pipeline_marks_failed_and_clears_chunks_when_storage_file_is_missing`

- [ ] **Step 4: Run the targeted tests to verify they pass**

Run: `python -m pytest backend/tests/test_pipeline_worker.py -q`
Expected: PASS, proving that the worker claims before running the pipeline and the pipeline now assumes the document was already claimed.

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/documents.py backend/app/workers/document_jobs.py backend/app/services/pipeline.py backend/tests/test_pipeline_worker.py
git commit -m "fix: claim pending document jobs before processing"
```

### Task 3: Verify Caller Contracts Stay Stable

**Files:**
- Modify: `backend/tests/test_documents_api.py`

- [ ] **Step 1: Write the focused caller regression test**

```python
def test_reindex_document_pending_job_is_claimed_only_once(client, monkeypatch):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    upload = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"semantic retrieval pipeline", "text/plain")},
    )
    document_id = upload.json()["documents"][0]["id"]

    calls: list[int] = []
    real_run_document_job = __import__("backend.app.api.documents", fromlist=["run_document_job"]).run_document_job

    def wrapped_run_document_job(*args, **kwargs):
        calls.append(kwargs["document_id"])
        return real_run_document_job(*args, **kwargs)

    monkeypatch.setattr("backend.app.api.documents.run_document_job", wrapped_run_document_job)

    first = client.post(
        f"/api/workspaces/{workspace_id}/documents/{document_id}/reindex",
        headers=headers,
    )
    second = client.post(
        f"/api/workspaces/{workspace_id}/documents/{document_id}/reindex",
        headers=headers,
    )
    detail = client.get(
        f"/api/workspaces/{workspace_id}/documents/{document_id}",
        headers=headers,
    )

    assert first.status_code == 202
    assert second.status_code == 202
    assert calls == [document_id]
    assert detail.status_code == 200
    assert detail.json()["status"] == "completed"
```

- [ ] **Step 2: Run the targeted API tests to verify they fail**

Run: `python -m pytest backend/tests/test_documents_api.py -q`
Expected: FAIL before Task 2 is in place because the current worker/pipeline boundary does not guarantee exactly-once claim behavior for repeated pending runs.

- [ ] **Step 3: Keep or remove the new regression test based on overlap**

If the existing API suite already proves caller-contract compatibility after Task 2, keep the file unchanged and rely on the existing upload/reindex/rename tests below:

- `test_upload_document_creates_metadata_and_enqueues_processing`
- `test_reindex_document_restores_search_hits_from_stored_file`
- `test_reindex_workspace_restores_search_hits_for_all_documents`
- `test_rename_document_moves_storage_and_refreshes_search_metadata`

If the new regression test adds unique value, keep it. Do not add any broader product behavior.

- [ ] **Step 4: Run the required verification commands**

Run: `python -m pytest backend/tests/test_document_service.py backend/tests/test_pipeline_worker.py backend/tests/test_documents_api.py -q`
Expected: PASS for the modified service, worker, and API surfaces.

Run: `python -m pytest backend/tests -q`
Expected: PASS with the current warning baseline only.

Run: `npm test`
Expected: PASS because no frontend contract changes were introduced.

- [ ] **Step 5: Commit**

```bash
git add backend/tests/test_document_service.py backend/tests/test_pipeline_worker.py backend/tests/test_documents_api.py backend/app/services/documents.py backend/app/workers/document_jobs.py backend/app/services/pipeline.py
git commit -m "test: verify worker claim stability regressions"
```

Only create this commit if Task 3 required an additional source or test change after Task 2. If all verification passes without further edits, skip this commit.
