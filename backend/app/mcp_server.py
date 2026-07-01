from __future__ import annotations

from mcp.server import FastMCP

from backend.app.mcp_tools import locate_document_excerpt, scan_import_documents


def create_mcp_app() -> FastMCP:
    app = FastMCP("learning-assistant-mcp")
    app.add_tool(scan_import_documents, name="scan_import_documents")
    app.add_tool(locate_document_excerpt, name="locate_document_excerpt")
    return app
