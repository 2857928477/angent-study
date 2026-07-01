from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


class EmbeddingProvider(Protocol):
    def embed_text(self, text: str) -> list[float]:
        ...


class ChatProvider(Protocol):
    def complete(self, prompt: str) -> str:
        ...


class RerankProvider(Protocol):
    def rerank(self, query: str, candidates: list[str]) -> list[int]:
        ...


@dataclass(slots=True)
class OpenAIChatProvider:
    model: str = "gpt-4o-mini"
    api_key: str = ""

    def complete(self, prompt: str) -> str:
        return f"OpenAI completion placeholder for {self.model}: {prompt[:120]}"


@dataclass(slots=True)
class OpenAIRerankProvider:
    model: str = "gpt-4o-mini"
    api_key: str = ""

    def rerank(self, query: str, candidates: list[str]) -> list[int]:
        return list(range(len(candidates)))
