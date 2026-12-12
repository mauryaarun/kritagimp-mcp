#!/usr/bin/env python3
"""Backward-compatible alias for kritagimp_mcp.server.

Old MCP client configs pointing at gimp_mcp_server.py keep working:
importing this module binds the unified KritaGIMP server module, and
running it as a script starts the same server.
"""
import sys

from kritagimp_mcp import server as _impl

sys.modules[__name__] = _impl

if __name__ == "__main__":
    _impl.main()
