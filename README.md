# GIMP MCP server + bridge

Lets an MCP client (LLM) drive a running **GIMP 3.x** session: create
canvases, draw shapes/text, stack imported/generated layers, transform,
export, and visually inspect the result.

```
MCP client ──stdio── gimp_mcp_server.py ──TCP localhost:9877── gimp_mcp_bridge.py (GIMP plug-in) ── GIMP 3
```

## Setup

1. **Install the bridge plug-in** (once):

   ```bash
   ./install_bridge.sh   # copies gimp_mcp_bridge.py to ~/.config/GIMP/<ver>/plug-ins/gimp_mcp_bridge/
   ```

   Restart GIMP after installing.

2. **Start the bridge** — or don't: with `GIMP_MCP_AUTOSTART=1` (default),
   the first tool call that finds no bridge listening launches GIMP with
   the plug-in started, waits for it to listen on `127.0.0.1:9877`, and
   retries the call. GIMP uses `$DISPLAY` when set (so you can watch it
   work), otherwise the server starts a private Xvfb. Autostarted
   processes are recorded in `/tmp/gimp_mcp_autostart.json`; GIMP's log
   goes to `/tmp/gimp_mcp_gimp.log`, the bridge's to
   `/tmp/gimp_mcp_bridge.log`. To start manually instead, use
   **Tools > MCP > Start MCP Socket Server** in GIMP.

3. **Start the MCP server**: point your MCP client at `mcp_client_config`
   (edit the absolute path in `args` if you moved this directory). It runs
   via `uv run --with mcp`, no venv needed.

Changing the port: set `GIMP_MCP_PORT` in **both** places (bridge inherits
the environment of the GIMP process; the server reads it from the MCP
client `env` block). `GIMP_MCP_HOST` and `GIMP_MCP_TIMEOUT` (seconds,
default 120) are server-side only. Autostart knobs (server-side):
`GIMP_MCP_AUTOSTART=0` disables launching GIMP, `GIMP_MCP_AUTOSTART_TIMEOUT`
(seconds, default 60) bounds the wait, `GIMP_MCP_GIMP_BIN` overrides the
`gimp` executable. Note autostart launches the *installed* plug-in, so
step 1 is still required once.

## Tools

| Tool | Purpose |
|---|---|
| `gimp_ping` | Bridge reachability + version + open-image count |
| `run_gimp_python` | Arbitrary GIMP Python in-session; namespace includes `Gimp, GimpUi, Gegl, Gio, GLib, math, json, get_image(), get_layer(), image_info(), layer_info()`; assign to `result` |
| `create_canvas` / `create_canvas_and_draw_shapes` | New filled RGB canvas (`create_canvas_and_draw_shapes` is the legacy name) |
| `open_image` | Open a file as a new displayed image |
| `import_image_as_layer` | Add a file (e.g. AI-generated PNG) as a layer, with offset/opacity |
| `list_images` | Open images + every layer's id/size/offset/opacity/mode |
| `inspect_canvas` | PNG preview of a canvas back to the LLM (downscaled copy; user image untouched) |
| `add_layer`, `add_text_layer` | Blank/filled layers; text layers (font/color/size) |
| `draw_line`, `draw_rectangle_outline` | Brush strokes on a given or new `Drawing` layer |
| `fill_rectangle`, `fill_ellipse` | Solid shapes, each its own layer |
| `set_layer_properties`, `duplicate_layer`, `delete_layer` | Layer rename/opacity/visibility/offset, copy, remove |
| `resize_image`, `crop_image`, `rotate_image` | Whole-image transforms (rotate: 90/180/270°) |
| `save_image` | Export `.png`/`.jpg` (from a flattened copy) or save `.xcf` |
| `close_image` | Close an image, discarding changes |

IDs: most tools take optional `image_id`/`layer_id` (default: first open
image / its top layer) and return the ids they created, so calls can be
chained. Validation errors (bad color/size/path) raise immediately;
bridge/connection failures return `{"status": "error", "error": ...}`.

## Protocol

One request per TCP connection: 4-byte big-endian length prefix + UTF-8
JSON (max 64 MiB). Requests: `ping`, `exec_python {code}`,
`list_images {image_id?}`, `export_preview {image_id?, max_dimension?}`,
`export_image {path, image_id?, flatten}`. The bridge buffers partial
reads per client on GLib's main loop, so payloads over 64 KiB and slow
senders work; execution itself runs on GIMP's main thread.

## Troubleshooting

- **Python plug-ins fail with `ModuleNotFoundError: gi`** — GIMP launches
  plug-ins with `#!/usr/bin/env python3`; if a venv/another python lacking
  PyGObject is first in `PATH`, every Python plug-in (including this one)
  fails to load. Launch GIMP with the system python3 first in PATH, e.g.
  `env -u VIRTUAL_ENV PATH=/usr/bin:$PATH gimp`. `install_bridge.sh` warns
  when the install-time `python3` can't import `gi`.
- **`Cannot connect to GIMP bridge`** — GIMP isn't running, the bridge
  wasn't started (Tools > MCP), or ports differ between GIMP's environment
  and the MCP client config.
- **`close_image` says it could not close an image** — GIMP's Python API
  can't enumerate displays, so the bridge can only close displays it
  created itself (via `create_canvas`/`open_image`). For images you opened
  manually, close their window in GIMP instead.
- **Tools menu entry missing** — bridge not installed / GIMP not restarted
  since installing; check `~/.config/GIMP/*/plug-ins/gimp_mcp_bridge/`.
- **Preview/export looks wrong** — `inspect_canvas` exports a flattened,
  optionally downscaled *copy*; the live image is never flattened by
  preview or png/jpg export.
- Bridge errors are logged to stderr of the GIMP process and to
  `/tmp/gimp_mcp_bridge.log`; `run_gimp_python` tracebacks come back in
  the tool response.

## Examples

See [`examples/`](examples/README.md) — prompts and their GIMP-painted
outputs (dog, home with garden, sunset lake).

## Tests

```bash
uv run --with mcp python -m unittest discover -s tests -v
```

Covers framing (partial/chunked/large replies) and validation against a
fake bridge. For a live check, install the bridge, start it in GIMP,
then call `gimp_ping` → `create_canvas` → `inspect_canvas`.
