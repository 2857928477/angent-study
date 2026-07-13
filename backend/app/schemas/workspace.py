from __future__ import annotations

from pydantic import BaseModel, field_validator


class WorkspaceNameRequest(BaseModel):
    name: str

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Workspace name is required")
        if len(normalized) > 120:
            raise ValueError("Workspace name must be at most 120 characters")
        return normalized


class WorkspaceCreate(WorkspaceNameRequest):
    pass


class WorkspaceUpdate(WorkspaceNameRequest):
    pass


class WorkspaceResponse(BaseModel):
    id: int
    name: str
    owner_user_id: int


class WorkspaceListResponse(BaseModel):
    items: list[WorkspaceResponse]
