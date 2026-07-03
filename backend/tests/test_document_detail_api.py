def _login(client):
    return client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "Password123!"},
    ).json()


def test_document_detail_returns_preview_and_supports_tag_updates(client):
    login = _login(client)
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    upload = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("notes.md", b"# Chapter 1\nLearning assistant overview", "text/markdown")},
    ).json()
    document_id = upload["documents"][0]["id"]

    detail = client.get(
        f"/api/workspaces/{workspace_id}/documents/{document_id}",
        headers=headers,
    )
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["filename"] == "notes.md"
    assert payload["document_kind"] == "text"
    assert payload["ocr_required"] is False
    assert payload["preview_sections"][0] == "Chapter 1"
    assert payload["preview_excerpt"].startswith("# Chapter 1")

    updated = client.patch(
        f"/api/workspaces/{workspace_id}/documents/{document_id}",
        headers=headers,
        json={"tags": ["study", "chapter-1"]},
    )
    assert updated.status_code == 200
    assert updated.json()["tags"] == ["study", "chapter-1"]


def test_document_detail_flags_scanned_files_for_ocr(client):
    login = _login(client)
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    upload = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("scan.png", b"\x89PNG\r\n\x1a\nscan", "image/png")},
    ).json()
    document_id = upload["documents"][0]["id"]

    detail = client.get(
        f"/api/workspaces/{workspace_id}/documents/{document_id}",
        headers=headers,
    )
    assert detail.status_code == 200
    assert detail.json()["ocr_required"] is True


def test_document_detail_returns_ocr_preview_for_image_documents(client):
    class StubOcrProvider:
        def extract_text(self, path):
            return "# OCR Title\nImage extracted text"

    client.app.state.services.ocr_provider = StubOcrProvider()
    login = _login(client)
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    upload = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("scan.png", b"\x89PNG\r\n\x1a\nscan", "image/png")},
    ).json()
    document_id = upload["documents"][0]["id"]

    detail = client.get(
        f"/api/workspaces/{workspace_id}/documents/{document_id}",
        headers=headers,
    )
    payload = detail.json()

    assert detail.status_code == 200
    assert payload["ocr_required"] is True
    assert payload["preview_excerpt"].startswith("# OCR Title")
    assert payload["preview_sections"][0] == "OCR Title"


def test_document_detail_returns_ocr_preview_for_scanned_pdf_documents(client):
    class StubExtractor:
        def extract(self, path, *, mime_type=""):
            return ""

    class StubOcrProvider:
        def __init__(self):
            self.pdf_calls = 0

        def extract_pdf_text(self, path):
            self.pdf_calls += 1
            return "# OCR PDF Title\nScanned PDF extracted text"

    ocr_provider = StubOcrProvider()
    client.app.state.services.extractor = StubExtractor()
    client.app.state.services.ocr_provider = ocr_provider
    login = _login(client)
    headers = {"Authorization": f"Bearer {login['access_token']}"}
    workspace_id = login["current_workspace"]["id"]

    upload = client.post(
        f"/api/workspaces/{workspace_id}/documents/upload",
        headers=headers,
        files={"files": ("scan.pdf", b"%PDF-1.7 scanned", "application/pdf")},
    )
    assert upload.status_code == 202
    upload_payload = upload.json()
    assert upload_payload["documents"]
    document_id = upload_payload["documents"][0]["id"]

    detail = client.get(
        f"/api/workspaces/{workspace_id}/documents/{document_id}",
        headers=headers,
    )
    payload = detail.json()

    assert detail.status_code == 200
    assert ocr_provider.pdf_calls == 1
    assert payload["document_kind"] == "pdf"
    assert payload["ocr_required"] is True
    assert payload["preview_excerpt"].startswith("# OCR PDF Title")
    assert payload["preview_sections"][0] == "OCR PDF Title"
