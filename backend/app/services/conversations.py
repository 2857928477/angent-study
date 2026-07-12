from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlmodel import Session, select

from backend.app.models.conversation import Conversation, ConversationTurn

_RECENT_TURN_LIMIT = 3
_CONTEXT_TEXT_LIMIT = 600
_CONTEXT_TOTAL_LIMIT = 1800
_RETRIEVAL_QUERY_LIMIT = 1000
_RETRIEVAL_PRIOR_QUESTION_LIMIT = 350


def create_conversation(
    session: Session,
    *,
    workspace_id: int,
    owner_user_id: int,
    title: str | None = None,
) -> Conversation:
    conversation = Conversation(
        workspace_id=workspace_id,
        owner_user_id=owner_user_id,
        title=(title or "Learning conversation").strip() or "Learning conversation",
    )
    session.add(conversation)
    session.commit()
    session.refresh(conversation)
    return conversation


def get_conversation_for_owner(
    session: Session,
    *,
    conversation_id: int,
    workspace_id: int,
    owner_user_id: int,
) -> Conversation | None:
    statement = select(Conversation).where(
        Conversation.id == conversation_id,
        Conversation.workspace_id == workspace_id,
        Conversation.owner_user_id == owner_user_id,
    )
    return session.exec(statement).first()


def list_conversations_for_owner(
    session: Session,
    *,
    workspace_id: int,
    owner_user_id: int,
) -> list[Conversation]:
    statement = (
        select(Conversation)
        .where(
            Conversation.workspace_id == workspace_id,
            Conversation.owner_user_id == owner_user_id,
        )
        .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
    )
    return list(session.exec(statement).all())


def list_conversation_turns(session: Session, *, conversation_id: int) -> list[ConversationTurn]:
    statement = (
        select(ConversationTurn)
        .where(ConversationTurn.conversation_id == conversation_id)
        .order_by(ConversationTurn.id.asc())
    )
    return list(session.exec(statement).all())


def list_recent_turns(
    session: Session,
    *,
    conversation_id: int,
    limit: int = _RECENT_TURN_LIMIT,
) -> list[ConversationTurn]:
    statement = (
        select(ConversationTurn)
        .where(ConversationTurn.conversation_id == conversation_id)
        .order_by(ConversationTurn.id.desc())
        .limit(limit)
    )
    return list(reversed(session.exec(statement).all()))


def save_conversation_turn(
    session: Session,
    *,
    conversation: Conversation,
    question: str,
    answer: str,
    grounded: bool,
    reason: str | None,
    citations: list[dict[str, Any]],
) -> ConversationTurn:
    turn = ConversationTurn(
        conversation_id=conversation.id,
        question=question,
        answer=answer,
        grounded=grounded,
        reason=reason,
        citations=citations,
    )
    conversation.updated_at = datetime.now(timezone.utc)
    session.add(conversation)
    session.add(turn)
    session.commit()
    session.refresh(turn)
    session.refresh(conversation)
    return turn


def update_conversation_title(
    session: Session,
    *,
    conversation: Conversation,
    title: str,
) -> Conversation:
    normalized = title.strip()
    if not normalized:
        raise ValueError("Conversation title is required")
    conversation.title = normalized
    conversation.updated_at = datetime.now(timezone.utc)
    session.add(conversation)
    session.commit()
    session.refresh(conversation)
    return conversation


def delete_conversation(session: Session, *, conversation: Conversation) -> None:
    for turn in list_conversation_turns(session, conversation_id=int(conversation.id or 0)):
        session.delete(turn)
    session.delete(conversation)
    session.commit()


def build_recent_turn_context(turns: list[ConversationTurn]) -> str:
    if not turns:
        return ""
    blocks: list[str] = []
    for turn in turns:
        parts = [
            f"User: {_compact_text(turn.question)}",
            f"Assistant: {_compact_text(turn.answer)}",
        ]
        source = _first_source_label(turn.citations)
        if source:
            parts.append(f"Source: {source}")
        blocks.append("\n".join(parts))

    heading = "Recent conversation:"
    selected: list[str] = []
    current_length = len(heading)
    for block in reversed(blocks):
        additional_length = len(block) + 1
        if current_length + additional_length > _CONTEXT_TOTAL_LIMIT:
            continue
        selected.append(block)
        current_length += additional_length
    return "\n".join([heading, *reversed(selected)])


def build_follow_up_retrieval_query(question: str, turns: list[ConversationTurn]) -> str:
    current = " ".join(question.split())
    if not turns:
        return current
    blocks = [current]
    current_length = len(current)
    for turn in reversed(turns[-_RECENT_TURN_LIMIT:]):
        prior_question = _compact_retrieval_text(turn.question)
        sources = _source_labels(turn.citations)
        lines = [f"Previous question: {prior_question}"]
        if sources:
            lines.append(f"Previous sources: {', '.join(sources)}")
        block = "\n".join(lines)
        if current_length + len(block) + 1 > _RETRIEVAL_QUERY_LIMIT:
            continue
        blocks.append(block)
        current_length += len(block) + 1
    return "\n".join(blocks)


def _compact_text(value: str) -> str:
    normalized = " ".join(value.split())
    if len(normalized) <= _CONTEXT_TEXT_LIMIT:
        return normalized
    return normalized[:_CONTEXT_TEXT_LIMIT].rstrip() + "..."


def _compact_retrieval_text(value: str) -> str:
    normalized = " ".join(value.split())
    if len(normalized) <= _RETRIEVAL_PRIOR_QUESTION_LIMIT:
        return normalized
    return normalized[:_RETRIEVAL_PRIOR_QUESTION_LIMIT].rstrip() + "..."


def _first_source_label(citations: list[dict[str, Any]]) -> str:
    if not citations:
        return ""
    citation = citations[0]
    filename = str(citation.get("filename") or "").strip()
    section = str(citation.get("section_heading") or "").strip()
    if filename and section:
        return f"{filename} / {section}"
    return filename or section


def _source_labels(citations: list[dict[str, Any]]) -> list[str]:
    labels: list[str] = []
    for citation in citations[:3]:
        label = _first_source_label([citation])
        if label and label not in labels:
            labels.append(label)
    return labels
