from types import SimpleNamespace

from backend.app.services.embeddings import OpenAIEmbeddingProvider
from backend.app.services.model_providers import OpenAIChatProvider, OpenAIRerankProvider


def test_openai_chat_provider_uses_chat_completions_with_custom_base_url(monkeypatch):
    captured: dict[str, object] = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured["create_kwargs"] = kwargs
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="remote chat response"))]
            )

    class FakeOpenAI:
        def __init__(self, *, api_key, base_url=None):
            captured["client_args"] = {"api_key": api_key, "base_url": base_url}
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr("backend.app.services.model_providers.OpenAI", FakeOpenAI)

    provider = OpenAIChatProvider(
        model="deepseek-v4-flash",
        api_key="sk-test",
        base_url="https://api.deepseek.com",
    )

    assert provider.complete("hello deepseek") == "remote chat response"
    assert captured["client_args"] == {
        "api_key": "sk-test",
        "base_url": "https://api.deepseek.com",
    }
    assert captured["create_kwargs"] == {
        "model": "deepseek-v4-flash",
        "messages": [{"role": "user", "content": "hello deepseek"}],
        "max_completion_tokens": 512,
    }


def test_openai_chat_provider_local_fallback_returns_demo_friendly_message():
    provider = OpenAIChatProvider(model="deepseek-v4-flash", api_key="")

    result = provider.complete(
        "You answer only from the provided evidence.\n"
        "Current question: 那我应该怎么复习？\n"
        "Evidence:\n"
        "[1] 选择题主要考查 ASCII、CPU、存储单位和网络基础。"
    )

    assert "当前使用本地兜底模式" in result
    assert "建议配置真实大模型 API 后进行最终演示" in result
    assert "You answer only from the provided evidence" not in result


def test_openai_rerank_provider_uses_chat_completions_with_custom_base_url(monkeypatch):
    captured: dict[str, object] = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured["create_kwargs"] = kwargs
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="[1, 0]"))]
            )

    class FakeOpenAI:
        def __init__(self, *, api_key, base_url=None):
            captured["client_args"] = {"api_key": api_key, "base_url": base_url}
            self.chat = SimpleNamespace(completions=FakeCompletions())

    monkeypatch.setattr("backend.app.services.model_providers.OpenAI", FakeOpenAI)

    provider = OpenAIRerankProvider(
        model="deepseek-v4-flash",
        api_key="sk-test",
        base_url="https://api.deepseek.com",
    )

    assert provider.rerank("rank this", ["alpha", "beta"]) == [1, 0]
    assert captured["client_args"] == {
        "api_key": "sk-test",
        "base_url": "https://api.deepseek.com",
    }
    assert captured["create_kwargs"]["model"] == "deepseek-v4-flash"
    assert captured["create_kwargs"]["max_completion_tokens"] == 128
    assert captured["create_kwargs"]["messages"][1]["content"].startswith(
        "You are a ranking assistant."
    )


def test_openai_embedding_provider_uses_custom_base_url(monkeypatch):
    captured: dict[str, object] = {}

    class FakeEmbeddings:
        def create(self, **kwargs):
            captured["create_kwargs"] = kwargs
            return SimpleNamespace(data=[SimpleNamespace(embedding=[0.25, 0.75])])

    class FakeOpenAI:
        def __init__(self, *, api_key, base_url=None):
            captured["client_args"] = {"api_key": api_key, "base_url": base_url}
            self.embeddings = FakeEmbeddings()

    monkeypatch.setattr("backend.app.services.embeddings.OpenAI", FakeOpenAI)

    provider = OpenAIEmbeddingProvider(
        model="text-embedding-3-small",
        api_key="sk-test",
        base_url="https://api.deepseek.com",
    )

    assert provider.embed_text("hello embedding") == [0.25, 0.75]
    assert captured["client_args"] == {
        "api_key": "sk-test",
        "base_url": "https://api.deepseek.com",
    }
    assert captured["create_kwargs"] == {
        "input": "hello embedding",
        "model": "text-embedding-3-small",
    }
