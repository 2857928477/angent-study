from __future__ import annotations

from pydantic import BaseModel

from backend.app.schemas.qa import QACitationResponse


class DocumentSummaryResponse(BaseModel):
    document_id: int
    summary: str
    key_points: list[str]
    grounded: bool
    reason: str | None
    citations: list[QACitationResponse]
