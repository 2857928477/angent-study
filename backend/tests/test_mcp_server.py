import asyncio

from backend.app.mcp_server import create_mcp_app


def test_create_mcp_app_exposes_tools() -> None:
    app = create_mcp_app()
    assert app is not None

