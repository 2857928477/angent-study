from backend.app.core.config import Settings
from backend.app.services.embeddings import HashEmbeddingProvider
from backend.app.services.embeddings import OpenAIEmbeddingProvider
from backend.app.services.model_providers import OpenAIChatProvider, OpenAIRerankProvider
from backend.app.services.runtime import build_runtime_services
from backend.app.services.vector_index import ChromaVectorIndex


def test_runtime_services_default_to_local_backends(tmp_path):
    settings = Settings(data_dir=tmp_path)

    services = build_runtime_services(settings)

    assert isinstance(services.embedder, HashEmbeddingProvider)
    assert isinstance(services.vector_index, ChromaVectorIndex)
    assert services.vector_store_backend == "chroma"
    assert services.ocr_backend == "paddleocr"
    assert services.ocr_provider is not None


def test_runtime_services_configures_openai_compatible_models_when_key_is_present(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        openai_api_key="sk-test",
        openai_base_url="https://api.deepseek.com",
        embedding_provider="openai",
        chat_provider="openai",
        rerank_provider="openai",
        openai_chat_model="deepseek-v4-flash",
        openai_embedding_model="text-embedding-3-small",
        openai_rerank_model="deepseek-v4-flash",
    )

    services = build_runtime_services(settings)

    assert services.embedding_backend == "openai"
    assert isinstance(services.embedder, OpenAIEmbeddingProvider)
    assert isinstance(services.chat_provider, OpenAIChatProvider)
    assert isinstance(services.rerank_provider, OpenAIRerankProvider)
    assert services.chat_provider.model == "deepseek-v4-flash"
    assert services.chat_provider.api_key == "sk-test"
    assert services.chat_provider.base_url == "https://api.deepseek.com"
    assert services.rerank_provider.model == "deepseek-v4-flash"
    assert services.rerank_provider.api_key == "sk-test"
    assert services.rerank_provider.base_url == "https://api.deepseek.com"
    assert services.chat_provider.complete("hello").startswith("hello")
    assert services.rerank_provider.rerank("q", ["a", "b"]) == [0, 1]


def test_runtime_services_uses_local_fallbacks_when_openai_key_is_missing(tmp_path):
    settings = Settings(
        data_dir=tmp_path,
        embedding_provider="openai",
        chat_provider="openai",
        rerank_provider="openai",
        openai_api_key="",
    )

    services = build_runtime_services(settings)

    assert services.embedding_backend == "hash"
    assert isinstance(services.embedder, HashEmbeddingProvider)
    assert services.chat_provider.complete("fallback prompt").startswith("fallback prompt")
    assert services.rerank_provider.rerank("query", ["one", "two"]) == [0, 1]
