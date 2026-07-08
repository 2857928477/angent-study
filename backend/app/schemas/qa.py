from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

QA_QUESTION_MAX_LENGTH = 500


class QAAskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=QA_QUESTION_MAX_LENGTH)
    mode: Literal["semantic", "keyword", "hybrid"] = "hybrid"
    document_id: int | None = None
    conversation_id: int | None = None
    tags: list[str] = Field(default_factory=list)
    file_extension: str | None = None

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Question is required")
        if not any(character.isalnum() for character in stripped):
            raise ValueError("Question must include searchable text")
        return value


class QACitationResponse(BaseModel):
    chunk_id: str
    document_id: int
    workspace_id: int
    filename: str
    storage_path: str
    excerpt: str
    score: float
    section_heading: str
    section_index: int
    metadata: dict[str, Any]


class QAAskResponse(BaseModel):
    question: str
    answer: str
    grounded: bool
    reason: str | None
    citations: list[QACitationResponse]
    conversation_id: int | None = None
