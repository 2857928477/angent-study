from pathlib import Path

from backend.app.services.ingestion import (
    IngestionResult,
    classify_document_kind,
    chunk_text,
    split_into_sections,
)


def test_classify_document_kind_detects_scanned_pdf() -> None:
    assert classify_document_kind("scan.pdf", b"%PDF-1.7", mime_type="application/pdf") == "pdf"


def test_classify_document_kind_detects_image_document() -> None:
    assert classify_document_kind("scan.png", b"\x89PNG\r\n\x1a\nbytes", mime_type="image/png") == "image"


def test_split_into_sections_preserves_heading_boundaries() -> None:
    text = "# Chapter 1\nIntro\n## Section A\nDetails"

    sections = split_into_sections(text)

    assert sections[0].heading == "Chapter 1"
    assert sections[1].heading == "Section A"


def test_chunk_text_produces_overlapping_chunks() -> None:
    chunks = chunk_text("a b c d e f g h i j", chunk_size=5, overlap=2)

    assert len(chunks) >= 2
    assert chunks[0] != chunks[1]
