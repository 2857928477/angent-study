from __future__ import annotations

from dataclasses import dataclass, field
from math import sqrt
from typing import Any

import chromadb


@dataclass(slots=True)
class VectorChunk:
    chunk_id: str
    document_id: int
    workspace_id: int
    text: str
    embedding: list[float]
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class SearchResult:
    chunk_id: str
    document_id: int
    workspace_id: int
    text: str
    score: float
    metadata: dict[str, Any]


class InMemoryVectorIndex:
    def __init__(self) -> None:
        self._chunks: dict[int, list[VectorChunk]] = {}

    def upsert_chunks(self, *, workspace_id: int, chunks: list[VectorChunk]) -> None:
        existing = {chunk.chunk_id: chunk for chunk in self._chunks.get(workspace_id, [])}
        for chunk in chunks:
            existing[chunk.chunk_id] = chunk
        self._chunks[workspace_id] = list(existing.values())

    def delete_document(self, *, workspace_id: int, document_id: int) -> None:
        self._chunks[workspace_id] = [
            chunk
            for chunk in self._chunks.get(workspace_id, [])
            if chunk.document_id != document_id
        ]

    def search(self, *, workspace_id: int, query_embedding: list[float], top_k: int = 3) -> list[SearchResult]:
        candidates = self._chunks.get(workspace_id, [])
        ranked = [
            SearchResult(
                chunk_id=chunk.chunk_id,
                document_id=chunk.document_id,
                workspace_id=chunk.workspace_id,
                text=chunk.text,
                score=_cosine_similarity(chunk.embedding, query_embedding),
                metadata=chunk.metadata,
            )
            for chunk in candidates
        ]
        ranked.sort(key=lambda item: item.score, reverse=True)
        return ranked[:top_k]

    def list_chunks(self, *, workspace_id: int) -> list[VectorChunk]:
        return list(self._chunks.get(workspace_id, []))

    def close(self) -> None:
        return None


class ChromaVectorIndex:
    def __init__(self, persist_dir: str) -> None:
        self._client = chromadb.PersistentClient(path=persist_dir)

    def _collection_name(self, workspace_id: int) -> str:
        return f"workspace_{workspace_id}"

    def _ensure_collection(self, workspace_id: int):
        return self._client.get_or_create_collection(name=self._collection_name(workspace_id))

    def _get_collection(self, workspace_id: int):
        try:
            return self._client.get_collection(name=self._collection_name(workspace_id))
        except chromadb.errors.NotFoundError:
            return None

    def upsert_chunks(self, *, workspace_id: int, chunks: list[VectorChunk]) -> None:
        if not chunks:
            return
        collection = self._ensure_collection(workspace_id)
        collection.upsert(
            ids=[chunk.chunk_id for chunk in chunks],
            documents=[chunk.text for chunk in chunks],
            embeddings=[chunk.embedding for chunk in chunks],
            metadatas=[
                {
                    "document_id": chunk.document_id,
                    "workspace_id": chunk.workspace_id,
                    **{
                        key: value
                        for key, value in chunk.metadata.items()
                        if isinstance(value, (str, int, float, bool))
                    },
                }
                for chunk in chunks
            ],
        )

    def delete_document(self, *, workspace_id: int, document_id: int) -> None:
        collection = self._get_collection(workspace_id)
        if collection is None:
            return
        collection.delete(where={"document_id": document_id})

    def search(self, *, workspace_id: int, query_embedding: list[float], top_k: int = 3) -> list[SearchResult]:
        collection = self._get_collection(workspace_id)
        if collection is None:
            return []
        result = collection.query(query_embeddings=[query_embedding], n_results=top_k)
        ids = result.get("ids", [[]])[0]
        documents = result.get("documents", [[]])[0]
        metadatas = result.get("metadatas", [[]])[0]
        distances = result.get("distances", [[]])[0]
        items: list[SearchResult] = []
        for chunk_id, text, metadata, distance in zip(ids, documents, metadatas, distances, strict=False):
            payload = metadata or {}
            items.append(
                SearchResult(
                    chunk_id=chunk_id,
                    document_id=int(payload.get("document_id", 0)),
                    workspace_id=int(payload.get("workspace_id", workspace_id)),
                    text=text,
                    score=1.0 / (1.0 + float(distance)),
                    metadata=dict(payload),
                )
            )
        return items

    def list_chunks(self, *, workspace_id: int) -> list[VectorChunk]:
        collection = self._get_collection(workspace_id)
        if collection is None:
            return []
        result = collection.get(include=["documents", "metadatas", "embeddings"])
        ids = result.get("ids", [])
        documents = result.get("documents", [])
        metadatas = result.get("metadatas", [])
        embeddings = result.get("embeddings", [])
        chunks: list[VectorChunk] = []
        for chunk_id, text, metadata, embedding in zip(ids, documents, metadatas, embeddings, strict=False):
            payload = metadata or {}
            embedding_values = [] if embedding is None else [float(value) for value in embedding]
            chunks.append(
                VectorChunk(
                    chunk_id=chunk_id,
                    document_id=int(payload.get("document_id", 0)),
                    workspace_id=int(payload.get("workspace_id", workspace_id)),
                    text=text,
                    embedding=embedding_values,
                    metadata=dict(payload),
                )
            )
        return chunks

    def close(self) -> None:
        self._client.close()


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    if len(left) != len(right):
        return 0.0
    numerator = sum(left_value * right_value for left_value, right_value in zip(left, right, strict=False))
    left_norm = sqrt(sum(value * value for value in left)) or 1.0
    right_norm = sqrt(sum(value * value for value in right)) or 1.0
    return numerator / (left_norm * right_norm)
