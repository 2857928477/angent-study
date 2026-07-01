from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from sqlalchemy import Column, JSON
from sqlalchemy.types import JSON
from sqlmodel import Field, SQLModel


class DocumentStatus(str, Enum):
    pending = "pending"
    processing = "processing"
    completed = "completed"
    failed = "failed"


class Document(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    workspace_id: int = Field(index=True, foreign_key="workspace.id")
    owner_user_id: int = Field(index=True, foreign_key="user.id")
    filename: str
    file_extension: str = Field(index=True)
    file_hash: str = Field(index=True)
    storage_path: str
    mime_type: str = ""
    page_count: int = 0
    file_size: int = 0
    status: DocumentStatus = Field(default=DocumentStatus.pending, index=True)
    tags: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    extra_metadata: dict = Field(default_factory=dict, sa_column=Column("metadata", JSON))
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
