from __future__ import annotations

from pydantic import BaseModel, Field

from backend.app.schemas.qa import QACitationResponse


class GroundedTextResponse(BaseModel):
    text: str
    citations: list[QACitationResponse]


class SectionSummaryResponse(BaseModel):
    heading: str
    summary: str
    citations: list[QACitationResponse]


class StudyQuestionResponse(BaseModel):
    question: str
    answer: str
    citations: list[QACitationResponse]


class DocumentSummaryResponse(BaseModel):
    document_id: int
    summary: str
    key_points: list[str]
    section_summaries: list[SectionSummaryResponse] = Field(default_factory=list)
    keywords: list[GroundedTextResponse] = Field(default_factory=list)
    review_outline: list[GroundedTextResponse] = Field(default_factory=list)
    study_questions: list[StudyQuestionResponse] = Field(default_factory=list)
    grounded: bool
    reason: str | None
    citations: list[QACitationResponse]
