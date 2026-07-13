from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

SearchMode = Literal["hybrid", "semantic", "keyword"]
AnswerLanguage = Literal["zh-CN", "en"]
QAScope = Literal["workspace", "current_document"]


class UserPreferenceUpdateRequest(BaseModel):
    default_search_mode: SearchMode | None = None
    answer_language: AnswerLanguage | None = None
    default_qa_scope: QAScope | None = None


class UserPreferenceResponse(BaseModel):
    default_search_mode: SearchMode
    answer_language: AnswerLanguage
    default_qa_scope: QAScope
    updated_at: datetime
