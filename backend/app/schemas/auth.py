from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field


class AuthCredentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8)


class AuthUserResponse(BaseModel):
    id: int
    email: EmailStr
    is_admin: bool


class WorkspaceResponse(BaseModel):
    id: int
    name: str
    owner_user_id: int


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: AuthUserResponse
    current_workspace: WorkspaceResponse

