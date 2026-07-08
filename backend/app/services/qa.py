from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from sqlmodel import Session

from backend.app.models.document import Document, DocumentStatus
from backend.app.services.documents import list_documents
from backend.app.services.search import combine_search_candidates, filter_search_results, rank_keyword_candidates
from backend.app.services.search_service import build_excerpt_location
from backend.app.services.vector_index import SearchResult

QAMode = Literal["semantic", "keyword", "hybrid"]

_REFUSAL_REASON = "insufficient_evidence"
_REFUSAL_ANSWER = "No sufficient evidence to answer this question."
_SEARCH_LIMIT = 20
_EVIDENCE_LIMIT = 5
_EVIDENCE_EXCERPT_CHAR_LIMIT = 800
_QUESTION_CHAR_LIMIT = 500


def ask_workspace_question(
    *,
    session: Session,
    workspace_id: int,
    question: str,
    mode: QAMode,
    document_id: int | None,
    tags: list[str] | None,
    file_extension: str | None,
    conversation_context: str | None = None,
    vector_index,
    embedder,
    chat_provider,
    rerank_provider,
    base_dir: Path | None,
) -> dict[str, Any]:
    normalized_question = question.strip()
    if not normalized_question:
        raise ValueError("Question is required")
    if not _has_searchable_text(normalized_question):
        raise ValueError("Question must include searchable text")
    if len(normalized_question) > _QUESTION_CHAR_LIMIT:
        raise ValueError(f"Question must be {_QUESTION_CHAR_LIMIT} characters or fewer")

    documents = list_documents(session, workspace_id=workspace_id)
    documents_by_id = {document.id: document for document in documents}
    eligible_documents_by_id = _filter_documents_for_question(
        documents_by_id=documents_by_id,
        document_id=document_id,
        tags=tags,
        file_extension=file_extension,
    )
    if not eligible_documents_by_id:
        return _build_refusal(question=normalized_question, citations=[])

    results = _retrieve_candidates(
        workspace_id=workspace_id,
        question=normalized_question,
        mode=mode,
        document_id=document_id,
        tags=tags,
        file_extension=file_extension,
        vector_index=vector_index,
        embedder=embedder,
        documents_by_id=eligible_documents_by_id,
    )
    if not results:
        return _build_refusal(question=normalized_question, citations=[])

    selected = _select_evidence(
        question=normalized_question,
        results=results,
        rerank_provider=rerank_provider,
    )
    citations = [
        _citation_payload(
            document=eligible_documents_by_id.get(result.document_id),
            result=result,
            base_dir=base_dir,
        )
        for result in selected
    ]
    if not selected:
        return _build_refusal(question=normalized_question, citations=[])
    prompt = _build_grounded_prompt(
        question=normalized_question,
        evidence=selected,
        conversation_context=conversation_context,
    )
    answer = chat_provider.complete(prompt).strip()
    if not answer or answer == "INSUFFICIENT_EVIDENCE":
        return _build_refusal(question=normalized_question, citations=citations)

    return {
        "question": normalized_question,
        "answer": answer,
        "grounded": True,
        "reason": None,
        "citations": citations,
    }


def _retrieve_candidates(
    *,
    workspace_id: int,
    question: str,
    mode: QAMode,
    document_id: int | None,
    tags: list[str] | None,
    file_extension: str | None,
    vector_index,
    embedder,
    documents_by_id: dict[int, Document],
) -> list[SearchResult]:
    semantic_results: list[SearchResult] = []
    if mode in {"semantic", "hybrid"}:
        semantic_results = vector_index.search(
            workspace_id=workspace_id,
            query_embedding=embedder.embed_text(question),
            top_k=_SEARCH_LIMIT,
        )

    keyword_results: list[SearchResult] = []
    if mode in {"keyword", "hybrid"}:
        keyword_results = rank_keyword_candidates(
            workspace_id=workspace_id,
            query=question,
            candidates=vector_index.list_chunks(workspace_id=workspace_id),
        )

    if mode == "semantic":
        ranked = semantic_results
    elif mode == "keyword":
        ranked = keyword_results
    else:
        ranked = combine_search_candidates(
            semantic_results=semantic_results,
            keyword_results=keyword_results,
            top_k=_SEARCH_LIMIT,
        )

    filtered = filter_search_results(
        results=[result for result in ranked if result.score > 0],
        documents_by_id=documents_by_id,
        document_id=document_id,
        tags=tags,
        file_extension=file_extension,
    )
    return filtered[:_SEARCH_LIMIT]


def _filter_documents_for_question(
    *,
    documents_by_id: dict[int, Document],
    document_id: int | None,
    tags: list[str] | None,
    file_extension: str | None,
) -> dict[int, Document]:
    tag_filter = {tag.strip().lower() for tag in tags or [] if tag.strip()}
    extension_filter = (file_extension or "").strip().lstrip(".").lower()
    filtered: dict[int, Document] = {}
    for current_id, document in documents_by_id.items():
        if document.status != DocumentStatus.completed:
            continue
        if document_id is not None and document.id != document_id:
            continue
        if extension_filter and document.file_extension.lower() != extension_filter:
            continue
        if tag_filter:
            document_tags = {tag.lower() for tag in document.tags}
            if not tag_filter.issubset(document_tags):
                continue
        filtered[current_id] = document
    return filtered


def _has_searchable_text(value: str) -> bool:
    return any(character.isalnum() for character in value)


def _select_evidence(*, question: str, results: list[SearchResult], rerank_provider) -> list[SearchResult]:
    if not results:
        return []
    window = _dedupe_evidence_by_excerpt(results[:_EVIDENCE_LIMIT])
    if len(window) > 1:
        ranking = rerank_provider.rerank(question, [_evidence_excerpt(item.text) for item in window])
        if not _is_valid_ranking(ranking=ranking, candidate_count=len(window)):
            ranking = list(range(len(window)))
        window = [window[index] for index in ranking]

    return window


def _dedupe_evidence_by_excerpt(results: list[SearchResult]) -> list[SearchResult]:
    selected: list[SearchResult] = []
    seen_texts: set[str] = set()
    for result in results:
        excerpt = _evidence_excerpt(result.text)
        if not excerpt or excerpt in seen_texts:
            continue
        seen_texts.add(excerpt)
        selected.append(result)
    return selected


def _build_grounded_prompt(
    *,
    question: str,
    evidence: list[SearchResult],
    conversation_context: str | None = None,
) -> str:
    parts = [
        "You answer only from the provided evidence.",
        "Use the recent conversation only to understand references in the current question.",
        "If the evidence is insufficient, return INSUFFICIENT_EVIDENCE.",
    ]
    if conversation_context:
        parts.extend(["", conversation_context.strip()])
    parts.extend([
        f"Current question: {question}",
        "Evidence:",
    ])
    for index, item in enumerate(evidence, start=1):
        parts.append(f"[{index}] {_evidence_excerpt(item.text)}")
    return "\n".join(parts)


def _citation_payload(*, document: Document | None, result: SearchResult, base_dir: Path | None) -> dict[str, Any]:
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
        "filename": document.filename if document is not None else "",
        "storage_path": location["storage_path"],
        "excerpt": excerpt,
        "score": result.score,
        "section_heading": location["section_heading"],
        "section_index": location["section_index"],
        "metadata": result.metadata,
    }


def _evidence_excerpt(text: str) -> str:
    normalized = " ".join(text.split())
    if len(normalized) <= _EVIDENCE_EXCERPT_CHAR_LIMIT:
        return normalized
    return normalized[:_EVIDENCE_EXCERPT_CHAR_LIMIT].rstrip() + "..."


def _is_valid_ranking(*, ranking: list[int], candidate_count: int) -> bool:
    if len(ranking) != candidate_count:
        return False
    return sorted(ranking) == list(range(candidate_count))


def _build_refusal(*, question: str, citations: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "question": question,
        "answer": _REFUSAL_ANSWER,
        "grounded": False,
        "reason": _REFUSAL_REASON,
        "citations": citations,
    }
