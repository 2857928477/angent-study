from sqlmodel import Session

from backend.app.models.document import DocumentStatus
from backend.app.services.documents import create_document_record
from backend.app.services.vector_index import VectorChunk


def test_upload_document_requires_authentication(client):
    response = client.post(
        "/api/workspaces/1/documents/upload",
        files={"files": ("notes.txt", b"private notes", "text/plain")},
    )

    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    documents = client.get(
        f"/api/workspaces/{login['current_workspace']['id']}/documents",
        headers=headers,
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Missing bearer token"
    assert documents.status_code == 200
    assert documents.json()["items"] == []


def test_upload_document_creates_metadata_and_enqueues_processing(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}

    response = client.post(
        f"/api/workspaces/{login['current_workspace']['id']}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"Chapter 1\nLearning Agent", "text/plain")},
    )

    assert response.status_code == 202
    payload = response.json()
    assert payload["documents"][0]["filename"] == "notes.txt"
    assert payload["documents"][0]["status"] == "pending"
    assert payload["documents"][0]["file_hash"]
    assert payload["summary"] == {"created": 1, "duplicate": 0, "refreshed": 0}

    detail = client.get(
        f"/api/workspaces/{login['current_workspace']['id']}/documents/{payload['documents'][0]['id']}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert detail.json()["status"] == "completed"
    assert "Chapter 1" in detail.json()["preview_excerpt"]


def test_workspace_document_list_isolated_by_owner(client):
    admin_login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    admin_headers = {"Authorization": f"Bearer {admin_login['access_token']}"}

    create = client.post(
        "/api/auth/register",
        json={"email": "other@example.com", "password": "Password123!"},
    ).json()
    other_headers = {"Authorization": f"Bearer {create['access_token']}"}

    client.post(
        f"/api/workspaces/{admin_login['current_workspace']['id']}/documents/upload",
        headers=admin_headers,
        files={"files": ("admin.txt", b"admin data", "text/plain")},
    )
    client.post(
        f"/api/workspaces/{create['current_workspace']['id']}/documents/upload",
        headers=other_headers,
        files={"files": ("other.txt", b"other data", "text/plain")},
    )

    admin_docs = client.get(
        f"/api/workspaces/{admin_login['current_workspace']['id']}/documents",
        headers=admin_headers,
    )
    other_docs = client.get(
        f"/api/workspaces/{create['current_workspace']['id']}/documents",
        headers=other_headers,
    )

    assert {doc["filename"] for doc in admin_docs.json()["items"]} == {"admin.txt"}
    assert {doc["filename"] for doc in other_docs.json()["items"]} == {"other.txt"}


def test_upload_duplicate_file_returns_same_document_id(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    first = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"same content", "text/plain")},
    )
    second = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("copy.txt", b"same content", "text/plain")},
    )

    assert first.status_code == 202
    assert second.status_code == 202
    assert first.json()["documents"][0]["id"] == second.json()["documents"][0]["id"]
    assert first.json()["documents"][0]["file_hash"] == second.json()["documents"][0]["file_hash"]
    assert second.json()["summary"] == {"created": 0, "duplicate": 1, "refreshed": 0}


def test_upload_duplicate_pending_file_does_not_requeue_processing(client, monkeypatch):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]
    calls: list[int] = []

    with Session(client.app.state.engine) as session:
        document = create_document_record(
            session,
            workspace_id=workspace_id,
            owner_user_id=login["user"]["id"],
            filename="notes.txt",
            content=b"same content",
            base_dir=client.app.state.settings.data_dir,
            mime_type="text/plain",
        )
        document.status = DocumentStatus.pending
        session.add(document)
        session.commit()
        document_id = document.id

    def fake_run_document_job(*args, **kwargs):
        calls.append(kwargs["document_id"])

    monkeypatch.setattr("backend.app.api.documents.run_document_job", fake_run_document_job)

    response = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("copy.txt", b"same content", "text/plain")},
    )

    assert response.status_code == 202
    assert response.json()["summary"] == {"created": 0, "duplicate": 1, "refreshed": 0}
    assert response.json()["documents"][0]["id"] == document_id
    assert calls == []


def test_upload_same_filename_with_new_content_updates_existing_document(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    first = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"first version about vectors", "text/plain")},
    )
    second = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"second version about retrieval", "text/plain")},
    )

    assert first.status_code == 202
    assert second.status_code == 202
    assert second.json()["documents"][0]["id"] == first.json()["documents"][0]["id"]
    assert second.json()["documents"][0]["file_hash"] != first.json()["documents"][0]["file_hash"]
    assert second.json()["summary"] == {"created": 0, "duplicate": 0, "refreshed": 1}

    detail = client.get(
        f"/api/workspaces/{workspace_id}/documents/{second.json()['documents'][0]['id']}",
        headers=headers,
    )
    listing = client.get(
        f"/api/workspaces/{workspace_id}/documents",
        headers=headers,
    )

    assert detail.status_code == 200
    assert detail.json()["status"] == "completed"
    assert "second version about retrieval" in detail.json()["preview_excerpt"]
    assert len(listing.json()["items"]) == 1


def test_upload_refreshed_pending_file_does_not_requeue_processing(client, monkeypatch):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]
    calls: list[int] = []

    with Session(client.app.state.engine) as session:
        document = create_document_record(
            session,
            workspace_id=workspace_id,
            owner_user_id=login["user"]["id"],
            filename="notes.txt",
            content=b"first version",
            base_dir=client.app.state.settings.data_dir,
            mime_type="text/plain",
        )
        document.status = DocumentStatus.pending
        session.add(document)
        session.commit()
        document_id = document.id

    def fake_run_document_job(*args, **kwargs):
        calls.append(kwargs["document_id"])

    monkeypatch.setattr("backend.app.api.documents.run_document_job", fake_run_document_job)

    response = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"second version", "text/plain")},
    )

    assert response.status_code == 202
    assert response.json()["summary"] == {"created": 0, "duplicate": 0, "refreshed": 1}
    assert response.json()["documents"][0]["id"] == document_id
    assert calls == []


def test_upload_refreshed_processing_file_does_not_requeue_processing(client, monkeypatch):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]
    calls: list[int] = []

    with Session(client.app.state.engine) as session:
        document = create_document_record(
            session,
            workspace_id=workspace_id,
            owner_user_id=login["user"]["id"],
            filename="notes.txt",
            content=b"first version",
            base_dir=client.app.state.settings.data_dir,
            mime_type="text/plain",
        )
        document.status = DocumentStatus.processing
        session.add(document)
        session.commit()
        document_id = document.id

    def fake_run_document_job(*args, **kwargs):
        calls.append(kwargs["document_id"])

    monkeypatch.setattr("backend.app.api.documents.run_document_job", fake_run_document_job)

    response = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"second version", "text/plain")},
    )

    assert response.status_code == 202
    assert response.json()["summary"] == {"created": 0, "duplicate": 0, "refreshed": 1}
    assert response.json()["documents"][0]["id"] == document_id
    assert calls == []


def test_delete_document_removes_detail_storage_and_search_hits(client):
    from pathlib import Path

    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    upload = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"retrieval and embeddings", "text/plain")},
    )
    document = upload.json()["documents"][0]
    storage_path = Path(client.app.state.settings.data_dir) / document["storage_path"]

    detail_before = client.get(
        f"/api/workspaces/{workspace_id}/documents/{document['id']}",
        headers=headers,
    )
    search_before = client.get(
        f"/api/workspaces/{workspace_id}/search",
        headers=headers,
        params={"q": "embeddings"},
    )

    assert detail_before.status_code == 200
    assert search_before.status_code == 200
    assert search_before.json()["items"]
    assert storage_path.exists()

    response = client.delete(
        f"/api/workspaces/{workspace_id}/documents/{document['id']}",
        headers=headers,
    )
    detail_after = client.get(
        f"/api/workspaces/{workspace_id}/documents/{document['id']}",
        headers=headers,
    )
    search_after = client.get(
        f"/api/workspaces/{workspace_id}/search",
        headers=headers,
        params={"q": "embeddings"},
    )
    listing_after = client.get(
        f"/api/workspaces/{workspace_id}/documents",
        headers=headers,
    )

    assert response.status_code == 204
    assert detail_after.status_code == 404
    assert search_after.status_code == 200
    assert search_after.json()["items"] == []
    assert listing_after.status_code == 200
    assert listing_after.json()["items"] == []
    assert not storage_path.exists()


def test_reindex_document_restores_search_hits_from_stored_file(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    upload = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"semantic retrieval pipeline", "text/plain")},
    )
    document = upload.json()["documents"][0]
    document_id = document["id"]

    detail_before = client.get(
        f"/api/workspaces/{workspace_id}/documents/{document_id}",
        headers=headers,
    )
    client.app.state.services.vector_index.delete_document(
        workspace_id=workspace_id,
        document_id=document_id,
    )
    search_without_index = client.get(
        f"/api/workspaces/{workspace_id}/search",
        headers=headers,
        params={"q": "retrieval"},
    )

    response = client.post(
        f"/api/workspaces/{workspace_id}/documents/{document_id}/reindex",
        headers=headers,
    )
    detail_after = client.get(
        f"/api/workspaces/{workspace_id}/documents/{document_id}",
        headers=headers,
    )
    search_after = client.get(
        f"/api/workspaces/{workspace_id}/search",
        headers=headers,
        params={"q": "retrieval"},
    )

    assert detail_before.status_code == 200
    assert search_without_index.status_code == 200
    assert search_without_index.json()["items"] == []
    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    assert detail_after.status_code == 200
    assert detail_after.json()["status"] == "completed"
    assert search_after.status_code == 200
    assert search_after.json()["items"]


def test_reindex_workspace_restores_search_hits_for_all_documents(client):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    first = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"semantic retrieval pipeline", "text/plain")},
    ).json()["documents"][0]
    second = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("outline.md", b"# Chapter 2\ncitation tracing matters", "text/markdown")},
    ).json()["documents"][0]

    client.app.state.services.vector_index.delete_document(
        workspace_id=workspace_id,
        document_id=first["id"],
    )
    client.app.state.services.vector_index.delete_document(
        workspace_id=workspace_id,
        document_id=second["id"],
    )

    search_without_index_first = client.get(
        f"/api/workspaces/{workspace_id}/search",
        headers=headers,
        params={"q": "retrieval"},
    )
    search_without_index_second = client.get(
        f"/api/workspaces/{workspace_id}/search",
        headers=headers,
        params={"q": "citation"},
    )

    response = client.post(
        f"/api/workspaces/{workspace_id}/documents/reindex",
        headers=headers,
    )
    search_after_first = client.get(
        f"/api/workspaces/{workspace_id}/search",
        headers=headers,
        params={"q": "retrieval"},
    )
    search_after_second = client.get(
        f"/api/workspaces/{workspace_id}/search",
        headers=headers,
        params={"q": "citation"},
    )

    assert search_without_index_first.status_code == 200
    assert search_without_index_second.status_code == 200
    assert search_without_index_first.json()["items"] == []
    assert search_without_index_second.json()["items"] == []
    assert response.status_code == 202
    assert response.json()["status"] == "pending"
    assert response.json()["document_count"] == 2
    assert search_after_first.status_code == 200
    assert search_after_second.status_code == 200
    assert search_after_first.json()["items"]
    assert search_after_second.json()["items"]


def test_reindex_workspace_skips_healthy_completed_documents(client, monkeypatch):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]
    document = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"healthy retrieval index", "text/plain")},
    ).json()["documents"][0]
    calls: list[int] = []

    def fake_run_document_job(*args, **kwargs):
        calls.append(kwargs["document_id"])

    monkeypatch.setattr("backend.app.api.documents.run_document_job", fake_run_document_job)

    response = client.post(
        f"/api/workspaces/{workspace_id}/documents/reindex",
        headers=headers,
    )
    detail = client.get(
        f"/api/workspaces/{workspace_id}/documents/{document['id']}",
        headers=headers,
    )

    assert response.status_code == 202
    assert response.json()["document_count"] == 1
    assert response.json()["reindexed_count"] == 0
    assert response.json()["orphaned_count"] == 0
    assert calls == []
    assert detail.json()["status"] == "completed"


def test_reindex_workspace_removes_orphaned_chunks_without_reembedding(client, monkeypatch):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]
    client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"healthy source document", "text/plain")},
    )
    orphan_text = "orphaned vector chunk"
    client.app.state.services.vector_index.upsert_chunks(
        workspace_id=workspace_id,
        chunks=[
            VectorChunk(
                chunk_id="orphan-chunk",
                document_id=999999,
                workspace_id=workspace_id,
                text=orphan_text,
                embedding=client.app.state.services.embedder.embed_text(orphan_text),
                metadata={},
            )
        ],
    )
    calls: list[int] = []

    def fake_run_document_job(*args, **kwargs):
        calls.append(kwargs["document_id"])

    monkeypatch.setattr("backend.app.api.documents.run_document_job", fake_run_document_job)

    response = client.post(
        f"/api/workspaces/{workspace_id}/documents/reindex",
        headers=headers,
    )
    chunks = client.app.state.services.vector_index.list_chunks(workspace_id=workspace_id)

    assert response.status_code == 202
    assert response.json()["reindexed_count"] == 0
    assert response.json()["orphaned_count"] == 1
    assert all(chunk.document_id != 999999 for chunk in chunks)
    assert calls == []


def test_reindex_workspace_does_not_requeue_pending_documents(client, monkeypatch):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]
    calls: list[int] = []

    with Session(client.app.state.engine) as session:
        document = create_document_record(
            session,
            workspace_id=workspace_id,
            owner_user_id=login["user"]["id"],
            filename="pending-notes.txt",
            content=b"still pending",
            base_dir=client.app.state.settings.data_dir,
            mime_type="text/plain",
        )
        document.status = DocumentStatus.pending
        session.add(document)
        session.commit()

    def fake_run_document_job(*args, **kwargs):
        calls.append(kwargs["document_id"])

    monkeypatch.setattr("backend.app.api.documents.run_document_job", fake_run_document_job)

    response = client.post(
        f"/api/workspaces/{workspace_id}/documents/reindex",
        headers=headers,
    )

    assert response.status_code == 202
    assert response.json()["document_count"] == 1
    assert calls == []


def test_rename_document_moves_storage_and_refreshes_search_metadata(client):
    from pathlib import Path

    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    upload = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"retrieval citation path", "text/plain")},
    )
    document = upload.json()["documents"][0]
    old_storage_path = Path(client.app.state.settings.data_dir) / document["storage_path"]

    response = client.post(
        f"/api/workspaces/{workspace_id}/documents/{document['id']}/rename",
        headers=headers,
        json={"filename": "renamed-notes.txt"},
    )
    detail_after = client.get(
        f"/api/workspaces/{workspace_id}/documents/{document['id']}",
        headers=headers,
    )
    search_after = client.get(
        f"/api/workspaces/{workspace_id}/search",
        headers=headers,
        params={"q": "citation"},
    )

    new_storage_path = Path(client.app.state.settings.data_dir) / "workspaces/1/documents/1/original/renamed-notes.txt"

    assert response.status_code == 202
    assert response.json()["filename"] == "renamed-notes.txt"
    assert response.json()["status"] == "pending"
    assert detail_after.status_code == 200
    assert detail_after.json()["filename"] == "renamed-notes.txt"
    assert detail_after.json()["status"] == "completed"
    assert search_after.status_code == 200
    assert search_after.json()["items"]
    assert search_after.json()["items"][0]["filename"] == "renamed-notes.txt"
    assert search_after.json()["items"][0]["metadata"]["document_path"].endswith("renamed-notes.txt")
    assert not old_storage_path.exists()
    assert new_storage_path.exists()


def test_rename_document_returns_conflict_when_storage_file_is_missing(client):
    from pathlib import Path

    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    upload = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"retrieval citation path", "text/plain")},
    )
    document = upload.json()["documents"][0]
    storage_path = Path(client.app.state.settings.data_dir) / document["storage_path"]
    storage_path.unlink()

    response = client.post(
        f"/api/workspaces/{workspace_id}/documents/{document['id']}/rename",
        headers=headers,
        json={"filename": "renamed-notes.txt"},
    )

    assert response.status_code == 409
    assert response.json()["detail"] == "Document storage file is missing"


def test_rename_document_to_same_filename_is_a_noop(client, monkeypatch):
    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]
    calls: list[int] = []

    upload = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.txt", b"retrieval citation path", "text/plain")},
    )
    document = upload.json()["documents"][0]

    def fake_run_document_job(*args, **kwargs):
        calls.append(kwargs["document_id"])

    monkeypatch.setattr("backend.app.api.documents.run_document_job", fake_run_document_job)

    response = client.post(
        f"/api/workspaces/{workspace_id}/documents/{document['id']}/rename",
        headers=headers,
        json={"filename": "notes.txt"},
    )

    assert response.status_code == 202
    assert response.json()["filename"] == "notes.txt"
    assert response.json()["status"] == "completed"
    assert calls == []


def test_upload_image_document_records_failed_ocr_error_after_worker_processing(client, monkeypatch):
    from backend.app.services.runtime import RuntimeServices

    class FailingOcrProvider:
        def extract_text(self, path):
            raise RuntimeError("ocr failed")

    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    app = client.app
    original_services = app.state.services
    app.state.services = RuntimeServices(
        extractor=original_services.extractor,
        embedder=original_services.embedder,
        vector_index=original_services.vector_index,
        embedding_backend=original_services.embedding_backend,
        vector_store_backend=original_services.vector_store_backend,
        ocr_backend=original_services.ocr_backend,
        ocr_provider=FailingOcrProvider(),
        chat_provider=original_services.chat_provider,
        rerank_provider=original_services.rerank_provider,
    )

    try:
        response = client.post(
            f"/api/workspaces/{login['current_workspace']['id']}/documents/upload",
            headers=headers,
            files={"files": ("broken.png", b"\x89PNG\r\n\x1a\nbroken", "image/png")},
        )
    finally:
        app.state.services = original_services

    assert response.status_code == 202
    payload = response.json()["documents"][0]
    assert payload["status"] == "pending"

    detail = client.get(
        f"/api/workspaces/{login['current_workspace']['id']}/documents/{payload['id']}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert detail.json()["status"] == "failed"
    assert detail.json()["metadata"]["ocr_used"] is True
    assert detail.json()["metadata"]["ocr_error"] == "ocr failed"


def test_failed_ocr_document_can_retry_to_completed_and_restore_search(client):
    from backend.app.services.runtime import RuntimeServices

    class FailingOcrProvider:
        def extract_text(self, path):
            raise RuntimeError("ocr failed before retry")

    class SuccessfulOcrProvider:
        def extract_text(self, path):
            return "Recovered OCR retrieval notes"

    login = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]
    app = client.app
    original_services = app.state.services

    def services_with(ocr_provider):
        return RuntimeServices(
            extractor=original_services.extractor,
            embedder=original_services.embedder,
            vector_index=original_services.vector_index,
            embedding_backend=original_services.embedding_backend,
            vector_store_backend=original_services.vector_store_backend,
            ocr_backend=original_services.ocr_backend,
            ocr_provider=ocr_provider,
            chat_provider=original_services.chat_provider,
            rerank_provider=original_services.rerank_provider,
        )

    app.state.services = services_with(FailingOcrProvider())
    try:
        upload = client.post(
            f"/api/workspaces/{workspace_id}/documents/upload",
            headers=headers,
            files={"files": ("retry.png", b"\x89PNG\r\n\x1a\nretry", "image/png")},
        )
        document_id = upload.json()["documents"][0]["id"]
        failed_detail = client.get(
            f"/api/workspaces/{workspace_id}/documents/{document_id}",
            headers=headers,
        )

        app.state.services = services_with(SuccessfulOcrProvider())
        retry = client.post(
            f"/api/workspaces/{workspace_id}/documents/{document_id}/reindex",
            headers=headers,
        )
        completed_detail = client.get(
            f"/api/workspaces/{workspace_id}/documents/{document_id}",
            headers=headers,
        )
        search = client.get(
            f"/api/workspaces/{workspace_id}/search",
            headers=headers,
            params={"q": "retrieval"},
        )
    finally:
        app.state.services = original_services

    assert failed_detail.json()["status"] == "failed"
    assert failed_detail.json()["metadata"]["ocr_error"] == "ocr failed before retry"
    assert retry.status_code == 202
    assert completed_detail.json()["status"] == "completed"
    assert completed_detail.json()["metadata"]["ocr_error"] is None
    assert "Recovered OCR retrieval notes" in completed_detail.json()["preview_excerpt"]
    assert search.json()["items"]
