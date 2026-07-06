from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from sqlmodel import Session

from backend.app.models.document import Document, DocumentStatus
from backend.app.services.embeddings import HashEmbeddingProvider
from backend.app.services.extractors import PlainTextExtractor
from backend.app.services.ingestion import build_ingestion_result, classify_document_kind
from backend.app.services.ocr import OcrProvider
from backend.app.services.vector_index import InMemoryVectorIndex, VectorChunk


@dataclass(slots=True)
class ProcessingResult:
    document_id: int
    chunk_count: int
    section_count: int


@dataclass(slots=True)
class ExtractedDocumentText:
    text: str
    used_ocr: bool


class DocumentProcessingPipeline:
    def __init__(
        self,
        *,
        extractor: PlainTextExtractor,
        embedder: HashEmbeddingProvider,
        vector_index: InMemoryVectorIndex,
        ocr_provider: OcrProvider | None = None,
    ) -> None:
        self.extractor = extractor
        self.embedder = embedder
        self.vector_index = vector_index
        self.ocr_provider = ocr_provider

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

    def _extract_document_text(self, path: Path, *, mime_type: str, document_kind: str) -> ExtractedDocumentText:
        if document_kind == "image":
            if self.ocr_provider is None:
                error = RuntimeError("OCR is disabled")
                error.used_ocr = True
                raise error
            try:
                text = self.ocr_provider.extract_text(path)
            except Exception as exc:
                exc.used_ocr = True
                raise
            if not text.strip():
                error = RuntimeError("OCR produced no text")
                error.used_ocr = True
                raise error
            return ExtractedDocumentText(text=text, used_ocr=True)

        if document_kind == "pdf":
            extracted_text = self.extractor.extract(path, mime_type=mime_type)
            if extracted_text.strip():
                return ExtractedDocumentText(text=extracted_text, used_ocr=False)
            if self.ocr_provider is None:
                error = RuntimeError("OCR is disabled")
                error.used_ocr = True
                raise error
            try:
                ocr_text = self.ocr_provider.extract_pdf_text(path)
            except Exception as exc:
                exc.used_ocr = True
                raise
            if not ocr_text.strip():
                error = RuntimeError("OCR produced no text")
                error.used_ocr = True
                raise error
            return ExtractedDocumentText(text=ocr_text, used_ocr=True)

        return ExtractedDocumentText(
            text=self.extractor.extract(path, mime_type=mime_type),
            used_ocr=False,
        )
