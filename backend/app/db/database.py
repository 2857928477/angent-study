from __future__ import annotations

from pathlib import Path

from sqlalchemy import Engine, create_engine
from sqlmodel import Session, SQLModel

from backend.app.core.config import Settings, build_runtime_paths


def build_engine(settings: Settings) -> Engine:
    runtime_paths = build_runtime_paths(settings)
    runtime_paths.data_dir.mkdir(parents=True, exist_ok=True)
    runtime_paths.storage_dir.mkdir(parents=True, exist_ok=True)
    runtime_paths.chroma_dir.mkdir(parents=True, exist_ok=True)
    runtime_paths.database_path.parent.mkdir(parents=True, exist_ok=True)
    return create_engine(
        f"sqlite:///{runtime_paths.database_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )


def create_db_and_tables(engine: Engine) -> None:
    from backend.app import models  # noqa: F401

    SQLModel.metadata.create_all(engine)


def get_session(engine: Engine):
    with Session(engine) as session:
        yield session
