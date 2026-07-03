from __future__ import annotations

from dataclasses import dataclass

from backend.app.core.config import Settings, build_runtime_paths
from backend.app.services.embeddings import HashEmbeddingProvider, OpenAIEmbeddingProvider
from backend.app.services.extractors import PlainTextExtractor
from backend.app.services.model_providers import OpenAIChatProvider, OpenAIRerankProvider
from backend.app.services.ocr import OcrProvider, PaddleOcrProvider
from backend.app.services.vector_index import ChromaVectorIndex, InMemoryVectorIndex


@dataclass(slots=True)
class RuntimeServices:
    extractor: PlainTextExtractor
    embedder: HashEmbeddingProvider | OpenAIEmbeddingProvider
    vector_index: InMemoryVectorIndex | ChromaVectorIndex
    embedding_backend: str
    vector_store_backend: str
    ocr_backend: str
    ocr_provider: OcrProvider | None
    chat_provider: OpenAIChatProvider
    rerank_provider: OpenAIRerankProvider

    def close(self) -> None:
        self.vector_index.close()


def build_runtime_services(settings: Settings) -> RuntimeServices:
    runtime_paths = build_runtime_paths(settings)
    use_openai_embeddings = settings.embedding_provider == "openai" and bool(settings.openai_api_key)
    embedding_backend = "openai" if use_openai_embeddings else "hash"
    vector_store_backend = settings.vector_store_backend
    if vector_store_backend == "chroma":
        vector_index = ChromaVectorIndex(str(runtime_paths.chroma_dir))
    else:
        vector_index = InMemoryVectorIndex()

    ocr_provider: OcrProvider | None = None
    ocr_backend = "disabled"
    if settings.ocr_enabled:
        ocr_provider = PaddleOcrProvider(language=settings.ocr_language)
        ocr_backend = "paddleocr"

    if use_openai_embeddings:
        embedder = OpenAIEmbeddingProvider(
            model=settings.openai_embedding_model,
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
    else:
        embedder = HashEmbeddingProvider(dimension=64)

    chat_provider = (
        OpenAIChatProvider(
            model=settings.openai_chat_model,
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
        if settings.chat_provider == "openai" and settings.openai_api_key
        else OpenAIChatProvider(
            model=settings.openai_chat_model,
            api_key="",
            base_url=settings.openai_base_url,
        )
    )
    rerank_provider = (
        OpenAIRerankProvider(
            model=settings.openai_rerank_model,
            api_key=settings.openai_api_key,
            base_url=settings.openai_base_url,
        )
        if settings.rerank_provider == "openai" and settings.openai_api_key
        else OpenAIRerankProvider(
            model=settings.openai_rerank_model,
            api_key="",
            base_url=settings.openai_base_url,
        )
    )

    return RuntimeServices(
        extractor=PlainTextExtractor(),
        embedder=embedder,
        vector_index=vector_index,
        embedding_backend=embedding_backend,
        vector_store_backend=vector_store_backend,
        ocr_backend=ocr_backend,
        ocr_provider=ocr_provider,
        chat_provider=chat_provider,
        rerank_provider=rerank_provider,
    )
