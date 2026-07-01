from __future__ import annotations

from pathlib import Path


def build_document_storage_path(*, workspace_id: str, document_id: str, filename: str) -> Path:
    safe_name = Path(filename).name
    return Path("workspaces") / workspace_id / "documents" / document_id / "original" / safe_name

