from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlmodel import Session

from backend.app.models.document import Document
from backend.app.services.search_service import build_excerpt_location
from backend.app.services.vector_index import SearchResult

_SUMMARY_CHUNK_LIMIT = 5
_SUMMARY_EXCERPT_CHAR_LIMIT = 800
_REFUSAL_REASON = "insufficient_evidence"
_MODEL_UNAVAILABLE_REASON = "model_unavailable"
_INVALID_GROUNDING_REASON = "invalid_grounding"
_CACHE_VERSION = "v1"


def summarize_document(
    *,
    session: Session,
    workspace_id: int,
    document: Document,
    vector_index,
    chat_provider,
    base_dir: Path | None,
) -> dict[str, Any]:
    evidence = _document_evidence(
        workspace_id=workspace_id,
        document=document,
        vector_index=vector_index,
    )
    if not evidence:
        return _build_controlled_result(
            document_id=_document_id(document),
            reason=_REFUSAL_REASON,
        )

    cache_key = _summary_cache_key(document=document, chat_provider=chat_provider)
    cached = _load_cached_summary(document=document, cache_key=cache_key)
    if cached is not None:
        return cached

    all_citations = [
        _citation_payload(document=document, result=result, base_dir=base_dir)
        for result in evidence
    ]
    if getattr(chat_provider, "is_available", True) is False:
        return _build_controlled_result(
            document_id=_document_id(document),
            reason=_MODEL_UNAVAILABLE_REASON,
            citations=all_citations,
        )

    batch_results: list[dict[str, Any]] = []
    for batch in _batch_evidence(evidence):
        prompt = _build_summary_prompt(document=document, evidence=batch)
        raw_answer = chat_provider.complete(prompt).strip()
        if not raw_answer or raw_answer == "INSUFFICIENT_EVIDENCE":
            continue
        parsed = _parse_summary_response(raw_answer, evidence_count=len(batch))
        if parsed is None:
            return _build_controlled_result(
                document_id=_document_id(document),
                reason=_INVALID_GROUNDING_REASON,
            )
        if parsed["insufficient_evidence"]:
            continue
        batch_results.append(
            _materialize_batch_result(
                parsed=parsed,
                document=document,
                evidence=batch,
                base_dir=base_dir,
            )
        )

    if not batch_results:
        return _build_controlled_result(
            document_id=_document_id(document),
            reason=_REFUSAL_REASON,
        )

    result = _combine_batch_results(document_id=_document_id(document), batches=batch_results)
    _store_cached_summary(
        session=session,
        document=document,
        cache_key=cache_key,
        result=result,
    )
    return result


def _document_evidence(*, workspace_id: int, document: Document, vector_index) -> list[SearchResult]:
    return [
        SearchResult(
            chunk_id=chunk.chunk_id,
            document_id=chunk.document_id,
            workspace_id=chunk.workspace_id,
            text=chunk.text,
            score=1.0,
            metadata=chunk.metadata,
        )
        for chunk in vector_index.list_chunks(workspace_id=workspace_id)
        if chunk.document_id == document.id
    ]


def _batch_evidence(evidence: list[SearchResult]) -> list[list[SearchResult]]:
    batches: list[list[SearchResult]] = []
    for offset in range(0, len(evidence), _SUMMARY_CHUNK_LIMIT):
        batches.append(evidence[offset : offset + _SUMMARY_CHUNK_LIMIT])
    return batches


def _build_summary_prompt(*, document: Document, evidence: list[SearchResult]) -> str:
    parts = [
        "Summarize the document only from the provided evidence.",
        "Return only JSON with summary, summary_citation_indexes, key_points, section_summaries,",
        "keywords, review_outline, study_questions, and insufficient_evidence.",
        "Every generated item must include citation_indexes using 1-based evidence numbers.",
        "If evidence is insufficient, set insufficient_evidence to true.",
        f"Document: {document.filename}",
        "Evidence:",
    ]
    for index, item in enumerate(evidence, start=1):
        heading = item.metadata.get("section_heading") or "Unspecified section"
        parts.append(f"[{index}] ({heading}) {_evidence_excerpt(item.text)}")
    return "\n".join(parts)


def _parse_summary_response(value: str, *, evidence_count: int) -> dict[str, Any] | None:
    normalized = value.strip()
    if normalized.startswith("```json") and normalized.endswith("```"):
        normalized = normalized[7:-3].strip()
    elif normalized.startswith("```") and normalized.endswith("```"):
        normalized = normalized[3:-3].strip()
    try:
        payload = json.loads(normalized)
    except (json.JSONDecodeError, TypeError):
        return None
    if not isinstance(payload, dict) or not isinstance(payload.get("insufficient_evidence"), bool):
        return None
    if payload["insufficient_evidence"]:
        return {"insufficient_evidence": True}

    summary = payload.get("summary")
    summary_indexes = _valid_indexes(payload.get("summary_citation_indexes"), evidence_count)
    if not isinstance(summary, str) or not summary.strip() or summary_indexes is None:
        return None

    key_points = _parse_grounded_text_items(payload.get("key_points"), evidence_count)
    section_summaries = _parse_section_items(payload.get("section_summaries"), evidence_count)
    keywords = _parse_grounded_text_items(payload.get("keywords"), evidence_count)
    review_outline = _parse_grounded_text_items(payload.get("review_outline"), evidence_count)
    study_questions = _parse_question_items(payload.get("study_questions"), evidence_count)
    if any(
        items is None
        for items in (key_points, section_summaries, keywords, review_outline, study_questions)
    ):
        return None
    return {
        "summary": summary.strip(),
        "summary_citation_indexes": summary_indexes,
        "key_points": key_points,
        "section_summaries": section_summaries,
        "keywords": keywords,
        "review_outline": review_outline,
        "study_questions": study_questions,
        "insufficient_evidence": False,
    }


def _parse_grounded_text_items(value: Any, evidence_count: int) -> list[dict[str, Any]] | None:
    if not isinstance(value, list):
        return None
    parsed: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict) or not isinstance(item.get("text"), str) or not item["text"].strip():
            return None
        indexes = _valid_indexes(item.get("citation_indexes"), evidence_count)
        if indexes is None:
            return None
        parsed.append({"text": item["text"].strip(), "citation_indexes": indexes})
    return parsed


def _parse_section_items(value: Any, evidence_count: int) -> list[dict[str, Any]] | None:
    if not isinstance(value, list):
        return None
    parsed: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            return None
        heading = item.get("heading")
        summary = item.get("summary")
        indexes = _valid_indexes(item.get("citation_indexes"), evidence_count)
        if not isinstance(heading, str) or not heading.strip():
            return None
        if not isinstance(summary, str) or not summary.strip() or indexes is None:
            return None
        parsed.append(
            {
                "heading": heading.strip(),
                "summary": summary.strip(),
                "citation_indexes": indexes,
            }
        )
    return parsed


def _parse_question_items(value: Any, evidence_count: int) -> list[dict[str, Any]] | None:
    if not isinstance(value, list):
        return None
    parsed: list[dict[str, Any]] = []
    for item in value:
        if not isinstance(item, dict):
            return None
        question = item.get("question")
        answer = item.get("answer")
        indexes = _valid_indexes(item.get("citation_indexes"), evidence_count)
        if not isinstance(question, str) or not question.strip():
            return None
        if not isinstance(answer, str) or not answer.strip() or indexes is None:
            return None
        parsed.append(
            {
                "question": question.strip(),
                "answer": answer.strip(),
                "citation_indexes": indexes,
            }
        )
    return parsed


def _valid_indexes(value: Any, evidence_count: int) -> list[int] | None:
    if not isinstance(value, list) or not value or any(type(index) is not int for index in value):
        return None
    indexes = list(dict.fromkeys(value))
    if any(index < 1 or index > evidence_count for index in indexes):
        return None
    return indexes


def _materialize_batch_result(
    *,
    parsed: dict[str, Any],
    document: Document,
    evidence: list[SearchResult],
    base_dir: Path | None,
) -> dict[str, Any]:
    citations = [
        _citation_payload(document=document, result=result, base_dir=base_dir)
        for result in evidence
    ]

    def cited(indexes: list[int]) -> list[dict[str, Any]]:
        return [citations[index - 1] for index in indexes]

    return {
        "summary": parsed["summary"],
        "key_points": [item["text"] for item in parsed["key_points"]],
        "section_summaries": [
            {
                "heading": item["heading"],
                "summary": item["summary"],
                "citations": cited(item["citation_indexes"]),
            }
            for item in parsed["section_summaries"]
        ],
        "keywords": [
            {"text": item["text"], "citations": cited(item["citation_indexes"])}
            for item in parsed["keywords"]
        ],
        "review_outline": [
            {"text": item["text"], "citations": cited(item["citation_indexes"])}
            for item in parsed["review_outline"]
        ],
        "study_questions": [
            {
                "question": item["question"],
                "answer": item["answer"],
                "citations": cited(item["citation_indexes"]),
            }
            for item in parsed["study_questions"]
        ],
        "citations": cited(parsed["summary_citation_indexes"]),
    }


def _combine_batch_results(*, document_id: int, batches: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "document_id": document_id,
        "summary": "\n\n".join(batch["summary"] for batch in batches),
        "key_points": _dedupe_strings(
            point for batch in batches for point in batch["key_points"]
        )[:10],
        "section_summaries": [
            item for batch in batches for item in batch["section_summaries"]
        ],
        "keywords": _dedupe_grounded_items(
            item for batch in batches for item in batch["keywords"]
        )[:12],
        "review_outline": [
            item for batch in batches for item in batch["review_outline"]
        ][:12],
        "study_questions": [
            item for batch in batches for item in batch["study_questions"]
        ][:12],
        "grounded": True,
        "reason": None,
        "citations": _dedupe_citations(
            citation for batch in batches for citation in batch["citations"]
        ),
    }


def _dedupe_strings(values) -> list[str]:
    return list(dict.fromkeys(values))


def _dedupe_grounded_items(values) -> list[dict[str, Any]]:
    unique: dict[str, dict[str, Any]] = {}
    for item in values:
        unique.setdefault(item["text"].casefold(), item)
    return list(unique.values())


def _dedupe_citations(values) -> list[dict[str, Any]]:
    unique: dict[str, dict[str, Any]] = {}
    for citation in values:
        unique.setdefault(citation["chunk_id"], citation)
    return list(unique.values())


def _summary_cache_key(*, document: Document, chat_provider) -> str:
    provider = type(chat_provider).__name__
    model = str(getattr(chat_provider, "model", "local"))
    return f"{_CACHE_VERSION}:{document.file_hash}:{provider}:{model}"


def _load_cached_summary(*, document: Document, cache_key: str) -> dict[str, Any] | None:
    cache = (document.extra_metadata or {}).get("summary_cache")
    if not isinstance(cache, dict) or cache.get("key") != cache_key:
        return None
    result = cache.get("result")
    return result if isinstance(result, dict) else None


def _store_cached_summary(
    *,
    session: Session,
    document: Document,
    cache_key: str,
    result: dict[str, Any],
) -> None:
    metadata = dict(document.extra_metadata or {})
    metadata["summary_cache"] = {"key": cache_key, "result": result}
    document.extra_metadata = metadata
    session.add(document)
    session.commit()
    session.refresh(document)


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


def _build_controlled_result(
    *,
    document_id: int,
    reason: str,
    citations: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "document_id": document_id,
        "summary": "",
        "key_points": [],
        "section_summaries": [],
        "keywords": [],
        "review_outline": [],
        "study_questions": [],
        "grounded": False,
        "reason": reason,
        "citations": citations or [],
    }


def _document_id(document: Document) -> int:
    return int(document.id or 0)
