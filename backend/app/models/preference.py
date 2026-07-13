from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlmodel import Field, SQLModel


class UserPreference(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(index=True, unique=True, foreign_key="user.id")
    default_search_mode: str = "hybrid"
    answer_language: str = "zh-CN"
    default_qa_scope: str = "workspace"
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
