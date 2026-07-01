from __future__ import annotations

from pydantic import BaseModel


class WorkspaceCreate(BaseModel):
    name: str


class WorkspaceResponse(BaseModel):
    id: int
    name: str
    owner_user_id: int


class WorkspaceListResponse(BaseModel):
    items: list[WorkspaceResponse]

