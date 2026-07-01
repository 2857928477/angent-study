from __future__ import annotations

from dataclasses import dataclass

from backend.app.core.config import Settings, build_runtime_paths
from backend.app.services.embeddings import HashEmbeddingProvider
from backend.app.services.extractors import PlainTextExtractor
from backend.app.services.model_providers import OpenAIChatProvider, OpenAIRerankProvider
from backend.app.services.ocr import OcrProvider, PaddleOcrProvider
from backend.app.services.vector_index import ChromaVectorIndex, InMemoryVectorIndex


@dataclass(slots=True)
class RuntimeServices:
    extractor: PlainTextExtractor
    embedder: HashEmbeddingProvider
    vector_index: InMemoryVectorIndex | ChromaVectorIndex
    embedding_backend: str
    vector_store_backend: str
    ocr_backend: str
    ocr_provider: OcrProvider | None
    chat_provider: OpenAIChatProvider
    rerank_provider: OpenAIRerankProvider


def build_runtime_services(settings: Settings) -> RuntimeServices:
    runtime_paths = build_runtime_paths(settings)
    embedding_backend = "openai" if settings.embedding_provider == "openai" and settings.openai_api_key else "hash"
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

    return RuntimeServices(
        extractor=PlainTextExtractor(),
        embedder=HashEmbeddingProvider(dimension=64),
        vector_index=vector_index,
        embedding_backend=embedding_backend,
        vector_store_backend=vector_store_backend,
        ocr_backend=ocr_backend,
        ocr_provider=ocr_provider,
        chat_provider=OpenAIChatProvider(api_key=settings.openai_api_key),
        rerank_provider=OpenAIRerankProvider(api_key=settings.openai_api_key),
    )
