from __future__ import annotations

from pathlib import Path

from sqlmodel import Session

from backend.app.models.document import Document, DocumentStatus
from backend.app.services.pipeline import DocumentProcessingPipeline


def process_document_job(
    session: Session,
    *,
    pipeline: DocumentProcessingPipeline,
    document_id: int,
    base_dir: Path,
):
    document = session.get(Document, document_id)
    if document is None:
        return None
    if document.status is not DocumentStatus.pending:
        return None
    return pipeline.process_document(session, document_id=document_id, base_dir=base_dir)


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
