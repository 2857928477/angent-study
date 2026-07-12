from pathlib import Path

from backend.app.core.config import RuntimePaths, Settings, build_runtime_paths


def test_build_runtime_paths_uses_data_dir(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, _env_file=None)

    paths = build_runtime_paths(settings)

    assert isinstance(paths, RuntimePaths)
    assert paths.data_dir == tmp_path
    assert paths.database_path == tmp_path / "learning_assistant.sqlite3"
    assert paths.storage_dir == tmp_path / "storage"
    assert paths.chroma_dir == tmp_path / "chroma"


def test_settings_exposes_default_workspace_name(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, _env_file=None)

    assert settings.default_workspace_name == "默认工作区"


def test_settings_default_to_deepseek_openai_compatible_base_url(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, _env_file=None)

    assert settings.openai_base_url == "https://api.deepseek.com"


def test_settings_default_to_local_chat_and_rerank_providers(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path, _env_file=None)

    assert settings.chat_provider == "local"
    assert settings.rerank_provider == "local"


def test_env_example_matches_local_provider_defaults() -> None:
    env_lines = Path(".env.example").read_text(encoding="utf-8").splitlines()
    values = dict(
        line.split("=", 1)
        for line in env_lines
        if line and not line.lstrip().startswith("#") and "=" in line
    )

    assert values["CHAT_PROVIDER"] == "local"
    assert values["RERANK_PROVIDER"] == "local"
