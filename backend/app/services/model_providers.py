from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Protocol

from openai import OpenAI


class EmbeddingProvider(Protocol):
    def embed_text(self, text: str) -> list[float]:
        ...


class ChatProvider(Protocol):
    def complete(self, prompt: str) -> str:
        ...


class RerankProvider(Protocol):
    def rerank(self, query: str, candidates: list[str]) -> list[int]:
        ...


def _local_completion(prompt: str, model: str) -> str:
    return (
        f"当前使用本地兜底模式（{model}），已完成检索、证据组织和接口流程。"
        "建议配置真实大模型 API 后进行最终演示；检索到的依据可在下方引用来源中查看。"
    )


def _local_rerank(candidates: list[str]) -> list[int]:
    return list(range(len(candidates)))


@dataclass(slots=True)
class OpenAIChatProvider:
    model: str = "deepseek-v4-flash"
    api_key: str = ""
    base_url: str = ""
    _client: Any | None = field(init=False, default=None, repr=False)

    @property
    def is_available(self) -> bool:
        return bool(self.api_key)

    def complete(self, prompt: str) -> str:
        client = self._get_client()
        if client is None:
            return _local_completion(prompt, self.model)
        try:
            response = client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                max_completion_tokens=512,
            )
        except Exception:
            return _local_completion(prompt, self.model)
        text = _extract_chat_completion_text(response)
        return text or _local_completion(prompt, self.model)

    def _get_client(self) -> Any | None:
        if not self.api_key:
            return None
        if self._client is None:
            self._client = OpenAI(api_key=self.api_key, base_url=self.base_url or None)
        return self._client


@dataclass(slots=True)
class OpenAIRerankProvider:
    model: str = "deepseek-v4-flash"
    api_key: str = ""
    base_url: str = ""
    _client: Any | None = field(init=False, default=None, repr=False)

    def rerank(self, query: str, candidates: list[str]) -> list[int]:
        client = self._get_client()
        if client is None:
            return _local_rerank(candidates)
        prompt = self._build_prompt(query=query, candidates=candidates)
        try:
            response = client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "Return only valid JSON."},
                    {"role": "user", "content": prompt},
                ],
                max_completion_tokens=128,
            )
        except Exception:
            return _local_rerank(candidates)
        output_text = _extract_chat_completion_text(response).strip()
        if not output_text:
            return _local_rerank(candidates)
        try:
            ranking = json.loads(output_text)
        except json.JSONDecodeError:
            return _local_rerank(candidates)
        if not isinstance(ranking, list):
            return _local_rerank(candidates)
        parsed: list[int] = []
        for item in ranking:
            if not isinstance(item, int):
                return _local_rerank(candidates)
            parsed.append(item)
        if sorted(parsed) != list(range(len(candidates))):
            return _local_rerank(candidates)
        return parsed

    def _build_prompt(self, *, query: str, candidates: list[str]) -> str:
        lines = [
            "You are a ranking assistant.",
            "Return only a JSON array of candidate indexes ordered from most relevant to least relevant.",
            f"Query: {query}",
            "Candidates:",
        ]
        for index, candidate in enumerate(candidates):
            lines.append(f"{index}: {candidate}")
        return "\n".join(lines)

    def _get_client(self) -> Any | None:
        if not self.api_key:
            return None
        if self._client is None:
            self._client = OpenAI(api_key=self.api_key, base_url=self.base_url or None)
        return self._client


def _extract_chat_completion_text(response: Any) -> str:
    choices = getattr(response, "choices", None) or []
    if not choices:
        return ""
    message = getattr(choices[0], "message", None)
    if message is None:
        return ""
    content = getattr(message, "content", "")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, dict):
                text = item.get("text")
                if isinstance(text, str):
                    parts.append(text)
        return "\n".join(parts)
    return ""
