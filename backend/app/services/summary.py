from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlmodel import Session

from backend.app.models.document import Document
from backend.app.services.search_service import build_excerpt_location
from backend.app.services.vector_index import SearchResult

_SUMMARY_CHUNK_LIMIT = 5
_SUMMARY_EXCERPT_CHAR_LIMIT = 800
_REFUSAL_REASON = "insufficient_evidence"


def summarize_document(
    *,
    session: Session,
    workspace_id: int,
    document: Document,
    vector_index,
    chat_provider,
    base_dir: Path | None,
) -> dict[str, Any]:
    chunks = [
        chunk
        for chunk in vector_index.list_chunks(workspace_id=workspace_id)
        if chunk.document_id == document.id
    ][:_SUMMARY_CHUNK_LIMIT]
    if not chunks:
        return _build_refusal(document_id=_document_id(document))

    evidence = [
        SearchResult(
            chunk_id=chunk.chunk_id,
            document_id=chunk.document_id,
            workspace_id=chunk.workspace_id,
            text=chunk.text,
            score=1.0,
            metadata=chunk.metadata,
        )
        for chunk in chunks
    ]
    prompt = _build_summary_prompt(document=document, evidence=evidence)
    raw_answer = chat_provider.complete(prompt).strip()
    if not raw_answer or raw_answer == "INSUFFICIENT_EVIDENCE":
        return _build_refusal(document_id=_document_id(document))

    summary, key_points = _parse_summary_response(raw_answer)
    if not summary:
        return _build_refusal(document_id=_document_id(document))

    citations = [
        _citation_payload(document=document, result=result, base_dir=base_dir)
        for result in evidence
    ]
    return {
        "document_id": _document_id(document),
        "summary": summary,
        "key_points": key_points,
        "grounded": True,
        "reason": None,
        "citations": citations,
    }


def _build_summary_prompt(*, document: Document, evidence: list[SearchResult]) -> str:
    parts = [
        "Summarize the document only from the provided evidence.",
        "Return one line starting with 'Summary:' and then a 'Key points:' list.",
        "If the evidence is insufficient, return INSUFFICIENT_EVIDENCE.",
        f"Document: {document.filename}",
        "Evidence:",
    ]
    for index, item in enumerate(evidence, start=1):
        parts.append(f"[{index}] {_evidence_excerpt(item.text)}")
    return "\n".join(parts)


def _parse_summary_response(value: str) -> tuple[str, list[str]]:
    summary_lines: list[str] = []
    key_points: list[str] = []
    in_key_points = False
    for raw_line in value.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        lowered = line.lower()
        if lowered.startswith("summary:"):
            summary_lines.append(line.split(":", 1)[1].strip())
            in_key_points = False
            continue
        if lowered.startswith("key points:"):
            in_key_points = True
            continue
        if in_key_points and line.startswith("-"):
            point = line.lstrip("-").strip()
            if point:
                key_points.append(point)
            continue
        if not in_key_points:
            summary_lines.append(line)
    return " ".join(summary_lines).strip(), key_points[:5]


def _citation_payload(*, document: Document, result: SearchResult, base_dir: Path | None) -> dict[str, Any]:
    excerpt = _evidence_excerpt(result.text)
    location = build_excerpt_location(
        document=document,
        excerpt=excerpt,
        metadata=result.metadata,
        base_dir=base_dir,
    )
    return {
        "chunk_id": result.chunk_id,
        "document_id": result.document_id,
        "workspace_id": result.workspace_id,
        "filename": document.filename,
        "storage_path": location["storage_path"],
        "excerpt": excerpt,
        "score": result.score,
        "section_heading": location["section_heading"],
        "section_index": location["section_index"],
        "metadata": result.metadata,
    }


def _evidence_excerpt(text: str) -> str:
    normalized = " ".join(text.split())
    if len(normalized) <= _SUMMARY_EXCERPT_CHAR_LIMIT:
        return normalized
    return normalized[:_SUMMARY_EXCERPT_CHAR_LIMIT].rstrip() + "..."


def _build_refusal(*, document_id: int) -> dict[str, Any]:
    return {
        "document_id": document_id,
        "summary": "",
        "key_points": [],
        "grounded": False,
        "reason": _REFUSAL_REASON,
        "citations": [],
    }


def _document_id(document: Document) -> int:
    return int(document.id or 0)
