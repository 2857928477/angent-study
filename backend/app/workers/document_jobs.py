from __future__ import annotations

from pathlib import Path

from sqlmodel import Session

from backend.app.services.documents import claim_pending_document
from backend.app.services.pipeline import DocumentProcessingPipeline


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
