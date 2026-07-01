from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from backend.app.services.extractors import IMAGE_EXTENSIONS


@dataclass(slots=True)
class Section:
    heading: str
    body: str


@dataclass(slots=True)
class IngestionResult:
    document_path: str
    sections: list[Section]
    chunks: list[str]


def classify_document_kind(filename: str, content: bytes, *, mime_type: str = "") -> str:
    suffix = Path(filename).suffix.lower()
    if suffix in {".pdf"} or mime_type == "application/pdf" or content.startswith(b"%PDF"):
        return "pdf"
    if suffix in {".docx", ".doc"}:
        return "word"
    if suffix in {".md", ".txt"}:
        return "text"
    if suffix in IMAGE_EXTENSIONS or mime_type.startswith("image/"):
        return "image"
    return "unknown"


def split_into_sections(text: str) -> list[Section]:
    sections: list[Section] = []
    current_heading = "导言"
    current_lines: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            if current_lines:
                sections.append(Section(heading=current_heading, body="\n".join(current_lines).strip()))
            current_heading = stripped.lstrip("#").strip() or "未命名章节"
            current_lines = []
        else:
            current_lines.append(line)
    if current_lines:
        sections.append(Section(heading=current_heading, body="\n".join(current_lines).strip()))
    return [section for section in sections if section.body]


def chunk_text(text: str, *, chunk_size: int = 800, overlap: int = 120) -> list[str]:
    tokens = text.split()
    if not tokens:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(tokens):
        end = min(len(tokens), start + chunk_size)
        chunks.append(" ".join(tokens[start:end]))
        if end == len(tokens):
            break
        start = max(0, end - overlap)
    return chunks


def build_ingestion_result(document_path: str, text: str) -> IngestionResult:
    sections = split_into_sections(text)
    chunks = chunk_text(text)
    return IngestionResult(document_path=document_path, sections=sections, chunks=chunks)
