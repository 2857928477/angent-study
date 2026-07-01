from backend.app.core.config import Settings
from backend.app.services.runtime import build_runtime_services


def test_runtime_services_choose_chroma_when_enabled(tmp_path):
    settings = Settings(data_dir=tmp_path, vector_store_backend="chroma")

    services = build_runtime_services(settings)

    assert services.vector_store_backend == "chroma"
    assert services.vector_index.__class__.__name__ == "ChromaVectorIndex"


def test_runtime_services_fallback_to_hash_embeddings_without_openai_key(tmp_path):
    settings = Settings(data_dir=tmp_path, embedding_provider="openai", openai_api_key="")

    services = build_runtime_services(settings)

    assert services.embedding_backend == "hash"


def test_runtime_services_can_disable_ocr(tmp_path):
    settings = Settings(data_dir=tmp_path, ocr_enabled=False)

    services = build_runtime_services(settings)

    assert services.ocr_backend == "disabled"
    assert services.ocr_provider is None
