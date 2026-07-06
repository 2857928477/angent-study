# Worker Unexpected Failure Fallback Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Prevent a claimed document job from remaining stuck in `processing` when the processing pipeline raises an unexpected exception.

**Architecture:** Keep the fallback at the worker lifecycle boundary. `process_document_job(...)` continues to claim the pending document before invoking the pipeline, then catches unexpected pipeline exceptions and writes a minimal `failed` state only if the document is still `processing`. The pipeline, API, database schema, frontend, and MCP contracts stay unchanged.

**Tech Stack:** FastAPI backend, SQLModel sessions, pytest.

---

### Task 1: Add Worker Fallback Regression Tests

**Files:**
- Modify: `backend/tests/test_pipeline_worker.py`

- [ ] **Step 1: Write the failing `process_document_job(...)` test**

Add a pipeline stub that raises after the document is claimed, then assert the worker marks the document failed, clears stale extracted text, writes the exception string to `extra_metadata["ocr_error"]`, sets `ocr_used` to `False`, and preserves the stored file path.

```python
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
```

- [ ] **Step 2: Run the focused test and verify it fails**

Run: `python -m pytest backend/tests/test_pipeline_worker.py::test_process_document_job_marks_processing_document_failed_when_pipeline_raises -q`

Expected: FAIL because the worker lets the exception escape.

- [ ] **Step 3: Write the failing `run_document_job(...)` test**

Patch `DocumentProcessingPipeline.process_document` so the fresh-session worker path raises after claim, then assert the persisted document becomes `failed` with readable metadata.

```python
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
```

- [ ] **Step 4: Run the fresh-session test and verify it fails**

Run: `python -m pytest backend/tests/test_pipeline_worker.py::test_run_document_job_marks_processing_document_failed_when_pipeline_raises -q`

Expected: FAIL because the raised exception is not converted to document metadata.

### Task 2: Implement Minimal Worker Fallback

**Files:**
- Modify: `backend/app/workers/document_jobs.py`
- Test: `backend/tests/test_pipeline_worker.py`

- [ ] **Step 1: Add a private fallback helper**

Add a helper that reloads the document, only writes when status is still `processing`, removes `extracted_text`, writes `ocr_error`, sets `ocr_used=False`, marks `failed`, updates `updated_at`, and commits.

```python
def _mark_processing_document_failed(
    session: Session,
    *,
    document_id: int,
    error: Exception,
) -> None:
    document = session.get(Document, document_id)
    if document is None or document.status != DocumentStatus.processing:
        return
    metadata = dict(document.extra_metadata or {})
    metadata.pop("extracted_text", None)
    metadata["ocr_error"] = str(error)
    metadata["ocr_used"] = False
    document.extra_metadata = metadata
    document.status = DocumentStatus.failed
    document.updated_at = datetime.utcnow()
    session.add(document)
    session.commit()
```

- [ ] **Step 2: Catch unexpected pipeline exceptions**

Wrap the pipeline call inside `process_document_job(...)`.

```python
try:
    return pipeline.process_document(session, document_id=document_id, base_dir=base_dir)
except Exception as exc:
    _mark_processing_document_failed(session, document_id=document_id, error=exc)
    return None
```

- [ ] **Step 3: Run focused worker tests**

Run: `python -m pytest backend/tests/test_pipeline_worker.py -q`

Expected: PASS.

### Task 3: Verify Scope and Regression Safety

**Files:**
- Modify: `backend/app/workers/document_jobs.py`
- Modify: `backend/tests/test_pipeline_worker.py`

- [ ] **Step 1: Run full backend tests**

Run: `python -m pytest backend -q`

Expected: PASS.

- [ ] **Step 2: Review git diff**

Run: `git diff -- backend/app/workers/document_jobs.py backend/tests/test_pipeline_worker.py docs/superpowers/plans/2026-07-06-worker-unexpected-failure-fallback.md`

Expected: only worker fallback, worker tests, and this plan changed.

- [ ] **Step 3: Commit scoped changes**

```bash
git add backend/app/workers/document_jobs.py backend/tests/test_pipeline_worker.py docs/superpowers/plans/2026-07-06-worker-unexpected-failure-fallback.md
git commit -m "fix: fail claimed document jobs on worker errors"
```
