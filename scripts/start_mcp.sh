#!/usr/bin/env bash
set -euo pipefail

export TWIGGY_MCP_HOST="0.0.0.0"
export TWIGGY_MCP_PORT="${PORT:-8001}"
exec python -m mcp_server
