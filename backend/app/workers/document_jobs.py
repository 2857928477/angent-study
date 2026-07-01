from __future__ import annotations

from pathlib import Path

from sqlmodel import Session

from backend.app.services.pipeline import DocumentProcessingPipeline


def process_document_job(
    session: Session,
    *,
    pipeline: DocumentProcessingPipeline,
    document_id: int,
    base_dir: Path,
):
    return pipeline.process_document(session, document_id=document_id, base_dir=base_dir)

