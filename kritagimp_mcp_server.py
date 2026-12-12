#!/usr/bin/env python3
"""Canonical entrypoint for the KritaGIMP MCP Server.

Run via MCP client config, e.g.:
  uv run --with mcp python /path/to/kritagimp_mcp_server.py
or `pip install .` then `kritagimp-mcp`.
"""
from kritagimp_mcp.server import main, mcp

if __name__ == "__main__":
    main()
