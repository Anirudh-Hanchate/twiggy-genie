"""Run the Twiggy Genie remote MCP server over Streamable HTTP.

Usage (from repo root):
    python -m mcp_server
"""

from __future__ import annotations

import logging
import os

import uvicorn

from mcp_server.server import create_mcp_app


def main() -> None:
    host = os.getenv("TWIGGY_MCP_HOST", "127.0.0.1")
    port = int(os.getenv("TWIGGY_MCP_PORT", "8001"))
    log_level = os.getenv("TWIGGY_LOG_LEVEL", "INFO").upper()

    logging.basicConfig(
        level=getattr(logging, log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    app = create_mcp_app()
    uvicorn.run(app, host=host, port=port, log_level=log_level.lower())


if __name__ == "__main__":
    main()
