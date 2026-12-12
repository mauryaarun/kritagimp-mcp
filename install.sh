#!/usr/bin/env bash
# Install both bridges: the GIMP 3 plug-in (bridges/gimp/) and the Krita
# plug-in (bridges/krita/). Restart GIMP/Krita afterwards.
# GIMP: start the bridge from Tools > MCP > Start MCP Socket Server (or autostart).
# Krita: the bridge auto-starts on launch.
set -euo pipefail

BRIDGE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$BRIDGE_DIR/bridges/gimp/gimp_mcp_bridge.py"
CONFIG_BASE="${XDG_CONFIG_HOME:-$HOME/.config}"

# Pick the newest GIMP config dir that exists, else default to 3.2.
GIMP_DIR=""
for d in "$CONFIG_BASE"/GIMP/*/; do
    [ -d "$d" ] && GIMP_DIR="$d"
done
[ -n "$GIMP_DIR" ] || GIMP_DIR="$CONFIG_BASE/GIMP/3.2/"

DEST="${GIMP_DIR}plug-ins/gimp_mcp_bridge"
mkdir -p "$DEST"
cp "$SRC" "$DEST/gimp_mcp_bridge.py"
chmod +x "$DEST/gimp_mcp_bridge.py"

echo "Installed bridge to: $DEST/gimp_mcp_bridge.py"
echo "Restart GIMP, then use Tools > MCP > Start MCP Socket Server."

# GIMP launches the plug-in with #!/usr/bin/env python3; that interpreter
# must be able to import gi (PyGObject), or every Python plug-in fails.
if ! python3 -c "import gi" 2>/dev/null; then
    echo "WARNING: $(command -v python3) cannot import gi (PyGObject)." >&2
    echo '         Launch GIMP with the system python3 first in PATH (e.g. env -u VIRTUAL_ENV PATH=/usr/bin:$PATH gimp),' >&2
    echo "         or install pygobject for the python3 that GIMP will use." >&2
fi

# --- Krita plug-in ---
KRITA_DATA="${XDG_DATA_HOME:-$HOME/.local/share}"
KRITA_PY="${KRITA_DATA}/krita/pykrita"
DEST_K="${KRITA_PY}/gimp_mcp_bridge_krita"
mkdir -p "$DEST_K"
cp "$BRIDGE_DIR/bridges/krita/gimp_mcp_bridge_krita/"*.py "$DEST_K/"
cp "$BRIDGE_DIR/bridges/krita/kritapykrita_gimp_mcp_bridge.desktop" "$KRITA_PY/"
echo "Installed Krita bridge to: $DEST_K (desktop file in $KRITA_PY)"
echo "Restart Krita; its MCP bridge auto-starts on launch (enable it under Settings > Python Plugin Manager if needed)."
