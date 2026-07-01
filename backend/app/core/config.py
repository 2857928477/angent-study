from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    app_name: str = "学习助手Agent"
    data_dir: Path = Field(default=Path("data"))
    default_workspace_name: str = "默认工作区"
    initial_admin_email: str = "admin@example.com"
    initial_admin_password: str = "Password123!"
    openai_api_key: str = ""
    embedding_provider: Literal["hash", "openai"] = "hash"
    chat_provider: Literal["placeholder", "openai"] = "placeholder"
    rerank_provider: Literal["placeholder", "openai"] = "placeholder"
    vector_store_backend: Literal["memory", "chroma"] = "memory"
    ocr_enabled: bool = True
    ocr_language: str = "ch"


@dataclass(slots=True)
class RuntimePaths:
    data_dir: Path
    database_path: Path
    storage_dir: Path
    chroma_dir: Path


def build_runtime_paths(settings: Settings) -> RuntimePaths:
    data_dir = Path(settings.data_dir)
    return RuntimePaths(
        data_dir=data_dir,
        database_path=data_dir / "learning_assistant.sqlite3",
        storage_dir=data_dir / "storage",
        chroma_dir=data_dir / "chroma",
    )
