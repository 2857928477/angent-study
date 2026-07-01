from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass, field
from typing import Any

from openai import OpenAI


@dataclass(slots=True)
class OpenAIEmbeddingProvider:
    model: str = "text-embedding-3-small"
    api_key: str = ""
    base_url: str = ""
    dimensions: int | None = None
    _client: Any | None = field(init=False, default=None, repr=False)

    def embed_text(self, text: str) -> list[float]:
        client = self._get_client()
        if client is None:
            return HashEmbeddingProvider().embed_text(text)
        kwargs: dict[str, Any] = {"input": text, "model": self.model}
        if self.dimensions is not None:
            kwargs["dimensions"] = self.dimensions
        try:
            response = client.embeddings.create(**kwargs)
        except Exception:
            return HashEmbeddingProvider().embed_text(text)
        data = getattr(response, "data", None) or []
        if not data:
            return HashEmbeddingProvider().embed_text(text)
        embedding = getattr(data[0], "embedding", None)
        if not isinstance(embedding, list):
            return HashEmbeddingProvider().embed_text(text)
        return [float(value) for value in embedding]

    def _get_client(self) -> Any | None:
        if not self.api_key:
            return None
        if self._client is None:
            self._client = OpenAI(api_key=self.api_key, base_url=self.base_url or None)
        return self._client


class HashEmbeddingProvider:
    def __init__(self, dimension: int = 128) -> None:
        self.dimension = dimension

    def embed_text(self, text: str) -> list[float]:
        vector = [0.0] * self.dimension
        for token in text.lower().split():
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            for index in range(self.dimension):
                vector[index] += digest[index % len(digest)] / 255.0
        norm = math.sqrt(sum(value * value for value in vector)) or 1.0
        return [value / norm for value in vector]
