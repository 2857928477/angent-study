from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DocumentResponse(BaseModel):
    id: int
    workspace_id: int
    owner_user_id: int
    filename: str
    file_extension: str
    file_hash: str
    storage_path: str
    mime_type: str
    page_count: int
    file_size: int
    status: str
    tags: list[str]
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]


class DocumentPreviewResponse(BaseModel):
    id: int
    workspace_id: int
    owner_user_id: int
    filename: str
    file_extension: str
    file_hash: str
    storage_path: str
    mime_type: str
    page_count: int
    file_size: int
    status: str
    tags: list[str]
    metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    document_kind: str
    ocr_required: bool
    preview_excerpt: str
    preview_sections: list[str]


class DocumentUploadSummary(BaseModel):
    created: int = 0
    duplicate: int = 0
    refreshed: int = 0


class DocumentUploadResponse(BaseModel):
    documents: list[DocumentPreviewResponse]
    summary: DocumentUploadSummary


class DocumentUpdateRequest(BaseModel):
    tags: list[str] = Field(default_factory=list)


class DocumentRenameRequest(BaseModel):
    filename: str = Field(min_length=1)
