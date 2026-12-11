"""Krita plug-in registration for the MCP bridge (loaded by Krita's Python plugin loader)."""
import krita
from .krita_mcp_bridge import KritaMcpExtension

Scripter.addExtension(KritaMcpExtension(krita.Krita.instance()))
