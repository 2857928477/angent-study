from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from sqlmodel import Session

from backend.app.models.document import Document, DocumentStatus
from backend.app.services.documents import claim_pending_document
from backend.app.services.pipeline import DocumentProcessingPipeline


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
    document.updated_at = datetime.now(timezone.utc)
    session.add(document)
    session.commit()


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
    try:
        return pipeline.process_document(session, document_id=document_id, base_dir=base_dir)
    except Exception as exc:
        session.rollback()
        _mark_processing_document_failed(session, document_id=document_id, error=exc)
        return None


def run_document_job(
    engine,
    *,
    services,
    document_id: int,
    base_dir: Path,
):
    pipeline = DocumentProcessingPipeline(
        extractor=services.extractor,
        embedder=services.embedder,
        vector_index=services.vector_index,
        ocr_provider=services.ocr_provider,
    )
    with Session(engine) as session:
        return process_document_job(
            session,
            pipeline=pipeline,
            document_id=document_id,
            base_dir=base_dir,
        )
