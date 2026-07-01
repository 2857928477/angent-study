from backend.app.core.config import Settings
from backend.app.services.embeddings import HashEmbeddingProvider
from backend.app.services.runtime import build_runtime_services
from backend.app.services.vector_index import InMemoryVectorIndex


def test_runtime_services_default_to_local_backends(tmp_path):
    settings = Settings(data_dir=tmp_path)

    services = build_runtime_services(settings)

    assert isinstance(services.embedder, HashEmbeddingProvider)
    assert isinstance(services.vector_index, InMemoryVectorIndex)
    assert services.ocr_backend == "paddleocr"
    assert services.ocr_provider is not None
