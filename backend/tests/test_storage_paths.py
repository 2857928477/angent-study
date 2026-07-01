from backend.app.services.storage import build_document_storage_path


def test_document_storage_path_uses_workspace_document_and_filename() -> None:
    path = build_document_storage_path(
        workspace_id="workspace-1",
        document_id="document-9",
        filename="Course Notes.pdf",
    )

    assert str(path).replace("\\", "/") == (
        "workspaces/workspace-1/documents/document-9/original/Course Notes.pdf"
    )
