import importlib
import sys

from fastapi.testclient import TestClient

from backend.app.core.config import Settings
from backend.app.main import build_app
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


def test_runtime_services_can_choose_openai_embedding_backend_when_key_is_present(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        embedding_provider="openai",
        openai_api_key="sk-test",
        openai_base_url="https://api.deepseek.com",
    )

    services = build_runtime_services(settings)

    assert services.embedding_backend == "openai"
    assert services.embedder.base_url == "https://api.deepseek.com"


def test_runtime_services_falls_back_to_hash_embeddings_without_openai_key_for_openai_provider(tmp_path):
    settings = Settings(data_dir=tmp_path, embedding_provider="openai", openai_api_key="")

    services = build_runtime_services(settings)

    assert services.embedding_backend == "hash"


def test_runtime_services_uses_openai_embeddings_when_enabled_and_key_present(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        embedding_provider="openai",
        openai_api_key="sk-test",
        openai_base_url="https://api.deepseek.com",
    )

    services = build_runtime_services(settings)

    assert services.embedding_backend == "openai"
    assert services.embedder.__class__.__name__ == "OpenAIEmbeddingProvider"
    assert services.embedder.base_url == "https://api.deepseek.com"


def test_app_shutdown_closes_runtime_services(settings, engine):
    app = build_app(settings, engine)

    class StubServices:
        def __init__(self) -> None:
            self.close_calls = 0

        def close(self) -> None:
            self.close_calls += 1

    services = StubServices()
    app.state.services = services

    with TestClient(app):
        pass

    assert services.close_calls == 1


def test_main_module_keeps_only_build_app_factory():
    sys.modules.pop("backend.app.main", None)

    module = importlib.import_module("backend.app.main")

    assert hasattr(module, "build_app")
    assert not hasattr(module, "app")


def test_asgi_module_exposes_application_instance():
    sys.modules.pop("backend.app.asgi", None)

    module = importlib.import_module("backend.app.asgi")

    assert hasattr(module, "app")
