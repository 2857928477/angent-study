from __future__ import annotations

from typing import Any

from backend.app.models.conversation import Conversation, ConversationTurn
from backend.app.models.document import Document


def get_cached_summary_result(document: Document) -> dict[str, Any] | None:
    cache = (document.extra_metadata or {}).get("summary_cache")
    if not isinstance(cache, dict):
        return None
    result = cache.get("result")
    if not isinstance(result, dict) or result.get("grounded") is not True:
        return None
    return result


def render_document_summary_markdown(*, document: Document, summary: dict[str, Any]) -> str:
    lines = [f"# {document.filename}", "", "## 摘要", "", str(summary.get("summary") or "")]
    _append_text_list(lines, "重点", summary.get("key_points"), value_key=None)
    _append_section_summaries(lines, summary.get("section_summaries"))
    _append_text_list(lines, "关键词", summary.get("keywords"), value_key="text")
    _append_text_list(lines, "复习提纲", summary.get("review_outline"), value_key="text")
    _append_study_questions(lines, summary.get("study_questions"))
    citations = _collect_summary_citations(summary)
    _append_citations(lines, citations)
    return "\n".join(lines).rstrip() + "\n"


def render_conversation_markdown(
    *,
    conversation: Conversation,
    turns: list[ConversationTurn],
) -> str:
    lines = [f"# {conversation.title}", ""]
    all_citations: list[dict[str, Any]] = []
    for index, turn in enumerate(turns, start=1):
        lines.extend(
            [
                f"## 问答 {index}",
                "",
                f"**问题：** {turn.question}",
                "",
                f"**回答：** {turn.answer}",
                "",
            ]
        )
        all_citations.extend(turn.citations)
    _append_citations(lines, _dedupe_citations(all_citations))
    return "\n".join(lines).rstrip() + "\n"


def _append_text_list(
    lines: list[str],
    heading: str,
    values: Any,
    *,
    value_key: str | None,
) -> None:
    if not isinstance(values, list) or not values:
        return
    lines.extend(["", f"## {heading}", ""])
    for item in values:
        value = item.get(value_key) if value_key and isinstance(item, dict) else item
        if isinstance(value, str) and value.strip():
            lines.append(f"- {value.strip()}")


def _append_section_summaries(lines: list[str], values: Any) -> None:
    if not isinstance(values, list) or not values:
        return
    lines.extend(["", "## 章节摘要", ""])
    for item in values:
        if not isinstance(item, dict):
            continue
        heading = str(item.get("heading") or "未命名章节")
        section_summary = str(item.get("summary") or "")
        lines.extend([f"### {heading}", "", section_summary, ""])


def _append_study_questions(lines: list[str], values: Any) -> None:
    if not isinstance(values, list) or not values:
        return
    lines.extend(["", "## 自测问题", ""])
    for index, item in enumerate(values, start=1):
        if not isinstance(item, dict):
            continue
        lines.extend(
            [
                f"{index}. {item.get('question', '')}",
                f"   - 答案：{item.get('answer', '')}",
            ]
        )


def _collect_summary_citations(summary: dict[str, Any]) -> list[dict[str, Any]]:
    citations: list[dict[str, Any]] = []
    direct = summary.get("citations")
    if isinstance(direct, list):
        citations.extend(item for item in direct if isinstance(item, dict))
    for key in ("section_summaries", "keywords", "review_outline", "study_questions"):
        values = summary.get(key)
        if not isinstance(values, list):
            continue
        for value in values:
            nested = value.get("citations") if isinstance(value, dict) else None
            if isinstance(nested, list):
                citations.extend(item for item in nested if isinstance(item, dict))
    return _dedupe_citations(citations)


def _append_citations(lines: list[str], citations: list[dict[str, Any]]) -> None:
    if not citations:
        return
    lines.extend(["", "## 来源", ""])
    for citation in citations:
        filename = str(citation.get("filename") or "未知文档")
        section = str(citation.get("section_heading") or "未定位章节")
        path = str(citation.get("storage_path") or "")
        excerpt = str(citation.get("excerpt") or "")
        lines.append(f"- **{filename} / {section}**：`{path}`")
        if excerpt:
            lines.append(f"  > {excerpt}")


def _dedupe_citations(citations: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique: dict[str, dict[str, Any]] = {}
    for citation in citations:
        key = str(citation.get("chunk_id") or "") or "|".join(
            [
                str(citation.get("filename") or ""),
                str(citation.get("section_heading") or ""),
                str(citation.get("storage_path") or ""),
            ]
        )
        unique.setdefault(key, citation)
    return list(unique.values())
