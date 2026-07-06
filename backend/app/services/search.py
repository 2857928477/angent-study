from __future__ import annotations

import re
from typing import Literal

from backend.app.models.document import Document, DocumentStatus
from backend.app.services.vector_index import SearchResult, VectorChunk

SearchMode = Literal["semantic", "keyword", "hybrid"]

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+", re.IGNORECASE)


def keyword_score(query: str, text: str) -> float:
    query_tokens = _normalize_tokens(query)
    if not query_tokens:
        return 0.0

    text_tokens = _normalize_tokens(text)
    text_blob = " ".join(text_tokens)
    matched = 0.0
    for token in query_tokens:
        if token in text_blob:
            matched += 1.0
            continue
        if any(candidate.startswith(token) for candidate in text_tokens):
            matched += 0.8

    return min(matched / len(query_tokens), 1.0)


def rank_keyword_candidates(
    *,
    workspace_id: int,
    query: str,
    candidates: list[VectorChunk],
) -> list[SearchResult]:
    ranked = [
        SearchResult(
            chunk_id=chunk.chunk_id,
            document_id=chunk.document_id,
            workspace_id=chunk.workspace_id,
            text=chunk.text,
            score=keyword_score(query, chunk.text),
            metadata=chunk.metadata,
        )
        for chunk in candidates
        if chunk.workspace_id == workspace_id
    ]
    ranked.sort(key=lambda item: item.score, reverse=True)
    return ranked


def combine_search_candidates(
    *,
    semantic_results: list[SearchResult],
    keyword_results: list[SearchResult],
    top_k: int,
) -> list[SearchResult]:
    merged: dict[str, SearchResult] = {}
    for result in semantic_results:
        merged[result.chunk_id] = SearchResult(
            chunk_id=result.chunk_id,
            document_id=result.document_id,
            workspace_id=result.workspace_id,
            text=result.text,
            score=result.score * 0.65,
            metadata=result.metadata,
        )

    for result in keyword_results:
        existing = merged.get(result.chunk_id)
        if existing is None:
            merged[result.chunk_id] = SearchResult(
                chunk_id=result.chunk_id,
                document_id=result.document_id,
                workspace_id=result.workspace_id,
                text=result.text,
                score=result.score * 0.35,
                metadata=result.metadata,
            )
            continue
        existing.score += result.score * 0.35
        if not existing.text:
            existing.text = result.text
        if not existing.metadata:
            existing.metadata = result.metadata

    ranked = sorted(merged.values(), key=lambda item: item.score, reverse=True)
    return ranked[:top_k]


def filter_search_results(
    *,
    results: list[SearchResult],
    documents_by_id: dict[int, Document],
    document_id: int | None = None,
    tags: list[str] | None = None,
    file_extension: str | None = None,
) -> list[SearchResult]:
    tag_filter = {tag.strip().lower() for tag in tags or [] if tag.strip()}
    extension_filter = (file_extension or "").strip().lstrip(".").lower()
    filtered: list[SearchResult] = []
    for result in results:
        document = documents_by_id.get(result.document_id)
        if document is None:
            continue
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
        filtered.append(result)
    return filtered


def filter_documents_for_search(
    *,
    documents_by_id: dict[int, Document],
    document_id: int | None = None,
    tags: list[str] | None = None,
    file_extension: str | None = None,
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


def _normalize_tokens(value: str) -> list[str]:
    return [token.lower() for token in _TOKEN_PATTERN.findall(value)]
