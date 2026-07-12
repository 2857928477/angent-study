from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ConversationCreateRequest(BaseModel):
    title: str | None = Field(default=None, max_length=120)


class ConversationUpdateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class ConversationTurnResponse(BaseModel):
    id: int
    question: str
    answer: str
    grounded: bool
    reason: str | None
    citations: list[dict[str, Any]]
    created_at: datetime


class ConversationResponse(BaseModel):
    id: int
    workspace_id: int
    owner_user_id: int
    title: str
    created_at: datetime
    updated_at: datetime
    turns: list[ConversationTurnResponse]
