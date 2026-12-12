# KritaGIMP MCP Server — create images with GIMP or Krita, from a prompt

**An MCP server that turns your AI assistant into a GIMP/Krita artist.**
Describe the image you want in plain language and the assistant creates
it natively inside a real **GIMP 3.x** or **Krita 5.x** session — drawing
layered shapes, brush strokes, and text, visually inspecting its own
work, fixing it, and exporting the finished piece as PNG/JPG (plus
GIMP `.xcf` / Krita `.kra` native). No manual clicking, no screenshots:
the artwork is built from editable layers in the app itself.

```
You ──prompt──▶ MCP client (e.g. OpenCode) ──stdio──▶ kritagimp_mcp_server.py
                                                          ├─ TCP localhost:9877 ─▶ bridges/gimp (GIMP plug-in)
                                                          └─ TCP localhost:9878 ─▶ bridges/krita (Krita plug-in)
```

GIMP tools are the unprefixed ones (`create_canvas`, `inspect_canvas`,
`run_gimp_python`, …); Krita equivalents carry a `krita_` prefix
(`krita_create_canvas`, `krita_inspect_canvas`, `run_krita_python`, …)
with parallel semantics — documents/layers addressed by name, defaults
resolve to the active document/node. A side-by-side render of 50 prompts
in both apps lives in [`examples/comparison20/`](examples/comparison20/README.md).

## What you can create

- **Illustrations from a description** — animals, scenes, posters,
  banners: layered ovals/rectangles/brush strokes/text composed into a
  finished picture (see [examples](examples/README.md)).
- **Composites** — import a generated or existing photo as a layer, put
  it on a designed background, add frames, borders, and captions.
- **Edits to existing images** — open a file, add elements or text,
  resize/crop/rotate, adjust layer opacity/visibility, export variants
  (`image.png`, `image.jpg` for sharing, `image.xcf` to keep editing).
- **Iterative artwork** — the assistant can render a preview of its own
  canvas (`inspect_canvas`), spot mistakes, and adjust layers before
  exporting, just like a human working at the canvas.

### Honest style note

Artwork is painted procedurally in the app, so it comes out as clean,
layered **illustration** by default. For a photo-realistic result,
generate or supply a photo first, then composite/grade it in GIMP or
Krita (`import_image_as_layer` / `krita_open_image` + filters via
`run_gimp_python` / `run_krita_python`) — the tools support both
workflows.

## How to use it

### Setup (once)

1. **Install the bridge plug-ins** (GIMP + Krita):

   ```bash
   ./install.sh   # GIMP: bridges/gimp/ → ~/.config/GIMP/<ver>/plug-ins/
                  # Krita: bridges/krita/ → ~/.local/share/krita/pykrita/
   ```

   Restart GIMP after installing.

   The same installer also installs the **Krita** plug-in
   (`krita_bridge/` → `~/.local/share/krita/pykrita/`). Restart Krita
   afterwards; its bridge auto-starts on launch (port 9878, no manual
   start needed — if it doesn't come up, enable “GIMP/Krita MCP Bridge”
   under **Settings > Python Plugin Manager**).

2. **Connect your MCP client:** point it at `mcp_client_config` (edit
   the absolute path in `args` if you moved this directory). It runs via
   `uv run --with mcp` — no venv needed. In OpenCode, `opencode mcp add`
   or `/mcps` manages the same entry.

3. **That's it** — no need to pre-start the apps. With autostart on
   (default), the first tool call launches GIMP and/or Krita with its
   bridge plug-in started, waits for it to listen, and retries your
   request. Prefer manual control? Start GIMP yourself and use
   **Tools > MCP > Start MCP Socket Server** (Krita's bridge auto-starts
   on launch once enabled).

### Display modes: GUI or headless, per app

Set `GIMP_MCP_MODE` / `KRITA_MCP_MODE` to `headless` (default), `gui`,
or `auto` (aliases: `display`→gui, `console`/`batch`→headless). Modes
apply when the server *autostarts* the app; check the effective state
any time with the `backends_status` tool.

| Mode | GIMP | Krita |
|---|---|---|
| `headless` (default) | True console mode (`gimp -i`, no display at all; displays are best-effort) | Private Xvfb — no window on your display (Krita's offscreen platform crashes on 5.3, so it still needs a virtual display) |
| `gui` | Always GUI (on `$DISPLAY`, else private Xvfb) | Always GUI (same fallback) |
| `auto` | GUI on `$DISPLAY` if set, else private Xvfb | GUI on `$DISPLAY` if set, else private Xvfb |

Headless is ideal for batch/agent runs (no window theft, works over
SSH); GUI mode lets you watch and take over the session yourself.
**Defaults:** unless you specify otherwise (env vars above, or in your
prompt — e.g. “open it in the GUI”, “flat vector shapes”), the server
runs **headless** and the assistant paints in **raster** style first
(brush strokes via `paint_strokes` / `krita_paint_strokes`). Both
options always remain available: vector/shape work uses the `fill_*`
tools, GUI work uses `*_MCP_MODE=gui|auto`.

### Creating an image (the normal flow)

Just ask your assistant, in the MCP client connected to this server:

| Prompt you might type | What happens |
|---|---|
| “create an image of a dog using gimp” | New canvas → layered dog drawing → preview check → export. See [examples/comparison20](examples/comparison20/README.md). |
| “build a home with garden in gimp as realistic” | Perspective house scene with gradient sky, textures, fence, flower beds. See [examples/comparison20](examples/comparison20/README.md). |
| “make a sunset over a mountain lake, 1600×1000, save it to Pictures” | Gradient sky/lake, mountain silhouettes, reflection. See [examples/comparison20](examples/comparison20/README.md). |
| “open ~/photo.jpg, add a ‘Road trip!’ caption at the bottom, export a JPG” | Opens the photo, adds a text layer, exports a copy — original untouched. |
| “put this generated image on a blue poster background with a white border and my name on it” | Canvas + `import_image_as_layer` + frame/caption layers + export. |

Behind the scenes each request runs the same loop:

1. **(Autostart)** GIMP + bridge launched if not already running.
2. **Canvas & layers** — `create_canvas` / `open_image`, then shapes,
   brush strokes, text, and imported photos stacked as layers.
3. **Inspect** — `inspect_canvas` returns a PNG preview the assistant
   can actually see, so it can correct proportions/colors/placement.
4. **Export** — `save_image` writes `.png`/`.jpg` (flattened copy — your
   live image stays layered) or `.xcf` for later editing.

### Tips for better results

- **Mention size and text**: “1600×1000 poster that says **Good Boy!**”
  beats “make a dog picture” — text content, placement intent, and canvas
  size all steer the drawing.
- **Ask for intermediate previews**: “draw it, show me, then fix the
  ears” works well because every step is a revisable layer.
- **Ask for the `.xcf` too** if you want to keep tweaking it yourself —
  PNG/JPG exports flatten a copy, the live document stays editable.
- **Bring your own photo** for realism: generate/supply an image file,
  ask the assistant to import and compose it in GIMP.

## Brushes and Krita animation

- **GIMP brushes**: `paint_strokes` uses GIMP's real brush engine —
  select any installed brush by name (`brush_name="2. Block 01"`, see
  `list_gimp_brushes`), set `hardness` (0–1), `opacity`, and brush
  `dynamics_name`; unknown brush names fall back to the current brush
  and the result reports `brush_used`. `paint_method` switches between
  `paintbrush`, `airbrush`, `eraser`, and `smudge`. `draw_line` also
  accepts `brush_name`. See [examples/comparison20](examples/comparison20/README.md).
- **Krita brushes**: `krita_paint_strokes` has two engines — `pixel`
  (default): simulated dab patterns (`round`/`flat`/`chalk`/`splatter`)
  blended per-dab in the bridge's pixel engine; and `native`: Krita's
  real paintop engine via `Node.paintLine`, with the foreground colour
  set from your colour and an optional named preset (`preset_name`,
  `pressure`). `krita_list_brush_presets` enumerates Krita's ~144 named
  paintop presets and `krita_set_brush_preset` selects one. Erasure is
  pixel-based (`krita_erase_strokes`, destination-out): Krita's native
  eraser mode/presets are *not* honoured by the `paintLine` API
  (probed live — it paints the foreground colour instead), so the
  pixel eraser is the reliable path.
- **Krita animation**: Krita's Python API has no keyframe-creation
  calls, so animations are built the supported way —
  `krita_create_animation` makes the animated document (fps + playback
  range + animation-enabled layer), frames are painted/exported as a
  PNG sequence, and `krita_import_frames` lands them as real keyframes
  via `Document.importAnimation`. `krita_export_frames` writes any
  frame range back out as PNGs, and `.kra` saves keep the native
  timeline. Try: “create a bouncing ball animation in Krita, 24 frames
  at 12 fps” (`krita_create_bouncing_ball_animation`) — see
  [examples/comparison20](examples/comparison20/README.md).

## Working on images you already have open

You don't have to start from a blank canvas. Point the assistant at any
image already open in GIMP (or ask it to `open_image` a file) and it can
read and modify it:

- **Defaults follow your focus.** When `image_id`/`layer_id` are omitted,
  tools act on the *active* image (the focused display GIMP reports) and
  the *selected* layer — the same image/layer the GIMP UI shows as
  current. (Limitation: GIMP's Python API can only map a display back to
  its image for displays the bridge created; for manually opened images
  it falls back to the first open image — pass explicit ids from
  `list_images` when in doubt.)
- **Read & analyse**: `analyse_image` reports size, layers, selection
  bounds, average/dominant colours, luminance range, and a grid of
  sampled colours; `sample_pixel` reads one composited pixel;
  `inspect_region` returns a zoomed preview of any region;
  `inspect_canvas` shows the whole image. The assistant can therefore
  answer “what colours are in this photo?”, “what's at (400, 300)?”,
  or check a corner at full resolution before editing it.
- **Modify**: adjust brightness/contrast, desaturate, or invert a layer
  (`apply_adjustment`); change blend modes (`set_layer_properties`);
  flip the image; make rectangular selections and fill them
  (`select_rectangle` + `fill_selection`); edit existing text layers
  (`edit_text_layer`); export a single layer (`export_layer`).
- **No undo/redo tool**: GIMP 3.2's plug-in API exposes no undo
  procedure (only undo-group management), so ask the assistant to
  duplicate a layer before destructive edits if you want an easy
  revert.

Example prompts: “analyse the open image and tell me its main colours” ·
“select the top-left quadrant and fill it red” · “brighten the selected
layer a bit and desaturate the background layer” · “zoom into the
bottom-right corner and tell me what's there” · “export just the logo
layer as a transparent PNG”.

## Tools

| Tool | Purpose |
|---|---|
| `backends_status` | Both backends at a glance: mode, host:port, bridge up/down, autostart pid/display — never launches anything |
| `gimp_ping` | Bridge reachability + version + open-image count (also triggers autostart) |
| `create_canvas` / `create_canvas_and_draw_shapes` | New filled RGB canvas (`create_canvas_and_draw_shapes` is the legacy name) |
| `open_image` | Open a file as a new displayed image |
| `import_image_as_layer` | Add a file (e.g. AI-generated PNG) as a layer, with offset/opacity |
| `list_images` | Open images (active flag, selected layers) + every layer's id/size/offset/opacity/mode |
| `analyse_image` | Measure an image: average/dominant colours, luminance, selection bounds, sampled-colour grid |
| `sample_pixel` | Composited colour at one (x, y) pixel (sRGB hex + linear RGBA) |
| `inspect_canvas` | PNG preview of a canvas back to the LLM (downscaled copy; live image untouched) |
| `inspect_region` | Zoomed PNG preview of one region (x, y, width, height) for detailed checks |
| `add_layer`, `add_text_layer` | Blank/filled layers; text layers (font/color/size) |
| `draw_line`, `draw_rectangle_outline` | Brush strokes on a given or new `Drawing` layer (`draw_line` accepts an optional `brush_name`) |
| `paint_strokes` | Freehand polyline with named GIMP brushes, hardness, opacity, dynamics, and paint method (paintbrush/airbrush/eraser/smudge) |
| `list_gimp_brushes` | List installed GIMP brush names |
| `fill_rectangle`, `fill_ellipse` | Solid shapes, each its own layer |
| `set_layer_properties`, `duplicate_layer`, `delete_layer` | Layer rename/opacity/visibility/offset/blend mode, copy, remove |
| `apply_adjustment` | Brightness/contrast (−1…1), desaturate, invert a layer |
| `edit_text_layer` | Change an existing text layer's text/colour/font |
| `resize_image`, `crop_image`, `rotate_image`, `flip_image` | Whole-image transforms (rotate: 90/180/270°; flip: horizontal/vertical) |
| `select_rectangle`, `fill_selection`, `clear_selection` | Rectangular selections and solid fills |
| `save_image` | Export `.png`/`.jpg` (from a flattened copy) or save `.xcf` |
| `export_layer` | Export one layer as its own image file |
| `close_image` | Close an image, discarding changes |
| `run_gimp_python` | Escape hatch: arbitrary GIMP 3 Python in-session (gradients, filters, custom painting) with helpers `get_image()` [active, else first], `get_layer()` [selected, else top], `image_info()`, `layer_info()`, `show_image()`, `close_image()`; assign to `result` |

IDs: most tools take optional `image_id`/`layer_id` (default: first open
image / its top layer) and return the ids they created, so calls can be
chained. Validation errors (bad color/size/path) raise immediately;
bridge/connection failures return `{"status": "error", "error": ...}`.

### Krita tools

Same operations against Krita documents (addressed by document/layer
**name**, or list index; `None` = active document/node):

| Tool | Purpose |
|---|---|
| `krita_ping`, `run_krita_python` | Bridge check; arbitrary Krita Python (`Krita`, `QImage`, … plus `get_document`/`get_layer` and pixel-painting helpers `fill_rect`, `fill_ellipse`, `fill_polygon`, `paint_polyline`, `flip_document`) |
| `krita_create_canvas`, `krita_open_image` | New RGBA document filled with a colour; open a file |
| `krita_list_images`, `krita_analyse_image`, `krita_sample_pixel` | Documents/layers, colour analysis, single-pixel sampling |
| `krita_inspect_canvas`, `krita_inspect_region` | PNG previews of the document / a region |
| `krita_add_layer`, `krita_fill_rectangle`, `krita_fill_ellipse`, `krita_draw_line` | Paint layers, solid shapes, brush strokes |
| `krita_paint_strokes` | Freehand polyline: pixel dab patterns (`round`/`flat`/`chalk`/`splatter`) or native Krita brush engine (`engine="native"`, optional `preset_name`/`pressure`) |
| `krita_erase_strokes` | Erase along a polyline (pixel destination-out) |
| `krita_list_brush_presets`, `krita_set_brush_preset` | Enumerate/select Krita's named paintop presets for interactive painting |
| `krita_create_animation`, `krita_import_frames`, `krita_export_frames`, `krita_animation_info`, `krita_create_bouncing_ball_animation` | Krita animation: animated document skeleton, frame-sequence import, frame PNG export, timeline info, end-to-end bouncing-ball demo |
| `krita_set_layer_properties`, `krita_duplicate_layer`, `krita_delete_layer` | Rename/opacity/visibility, copy, remove nodes |
| `krita_resize_image`, `krita_rotate_image`, `krita_crop_image`, `krita_flip_image` | Scale, rotate any angle, crop, flip (paint layers) |
| `krita_save_image`, `krita_export_layer` | Export PNG/JPG or native `.kra`; export one layer |
| `krita_close_image` | Close a document (marks it saved first to avoid save dialogs) |

Krita limitations today: no text-layer tool yet (use
`run_krita_python`), flip is pixel-based on paint layers, and selection
introspection returns `null` in `krita_analyse_image` (plug-in API
limitation).

## Configuration

Server-side environment variables (set in your MCP client's `env` block):

| Variable | Default | Meaning |
|---|---|---|
| `GIMP_MCP_HOST` | `127.0.0.1` | Bridge host (localhost only by design) |
| `GIMP_MCP_PORT` | `9877` | Bridge port — must match the bridge's environment |
| `GIMP_MCP_TIMEOUT` | `120` | Seconds to wait for a bridge reply |
| `GIMP_MCP_AUTOSTART` | `1` | Launch GIMP on first tool call if no bridge is listening |
| `GIMP_MCP_AUTOSTART_TIMEOUT` | `60` | Seconds to wait for autostarted GIMP to listen |
| `GIMP_MCP_GIMP_BIN` | `gimp` | GIMP executable used by autostart |
| `GIMP_MCP_MODE` | `headless` | GIMP display mode: `headless` (default)/`gui`/`auto` |
| `GIMP_RENDER_MODE` | inherits `KRITAGIMP_RENDER_MODE` | GIMP render default: `raster` (default)/`vector` |
| `KRITA_MCP_HOST` | `127.0.0.1` | Krita bridge host |
| `KRITA_MCP_PORT` | `9878` | Krita bridge port — must match the Krita plug-in's environment |
| `KRITA_MCP_AUTOSTART` | `1` | Launch Krita on first `krita_*` call if its bridge isn't listening |
| `KRITA_MCP_BIN` | `krita` | Krita executable used by autostart |
| `KRITA_MCP_MODE` | `headless` | Krita display mode: `headless` (default, = private Xvfb)/`gui`/`auto` |
| `KRITAGIMP_RENDER_MODE` | `raster` | Global render default: `raster` (brush/pixel) or `vector` (flat shapes) |
| `KRITA_RENDER_MODE` | inherits `KRITAGIMP_RENDER_MODE` | Krita render default override |

Autostart details: GIMP uses `$DISPLAY` when set (you can watch it work),
otherwise the server starts a private Xvfb. Autostarted processes are
recorded in `/tmp/gimp_mcp_autostart.json`; logs go to
`/tmp/gimp_mcp_gimp.log` (GIMP) and `/tmp/gimp_mcp_bridge.log` (bridge).
Autostart launches the *installed* plug-in, so setup step 1 is still
required once. Changing the port means setting `GIMP_MCP_PORT` in **both**
the bridge's environment and the server's.

## Troubleshooting

- **`Cannot connect to GIMP bridge`** — autostart is disabled
  (`GIMP_MCP_AUTOSTART=0`) and GIMP/the bridge isn't running, ports differ
  between bridge and server, or autostart failed (check
  `/tmp/gimp_mcp_gimp.log`; is the plug-in installed?).
- **Python plug-ins fail with `ModuleNotFoundError: gi`** — GIMP launches
  plug-ins with `#!/usr/bin/env python3`; if a venv/another python lacking
  PyGObject is first in `PATH`, every Python plug-in fails to load. Launch
  GIMP with the system python3 first in PATH, e.g.
  `env -u VIRTUAL_ENV PATH=/usr/bin:$PATH gimp`. (`install_bridge.sh`
  warns when the install-time `python3` can't import `gi`. Autostart
  already sanitizes the child PATH this way.)
- **Tools menu entry missing in GIMP** — bridge not installed / GIMP not
  restarted since installing; check
  `~/.config/GIMP/*/plug-ins/gimp_mcp_bridge/`.
- **`close_image` says it could not close an image** — GIMP's Python API
  can't enumerate displays, so the bridge can only close displays it
  created itself (via `create_canvas`/`open_image`). For images you
  opened manually, close their window in GIMP instead.
- **Preview/export looks wrong** — `inspect_canvas` exports a flattened,
  optionally downscaled *copy*; the live image is never flattened by
  preview or png/jpg export.
- Bridge errors are logged to stderr of the GIMP process and to
  `/tmp/gimp_mcp_bridge.log`; `run_gimp_python` tracebacks come back in
  the tool response.
- **Krita bridge not listening** — the plug-in may be disabled: enable
  “GIMP/Krita MCP Bridge” in **Settings > Python Plugin Manager**
  (or add `enable_gimp_mcp_bridge_krita=true` under `[python]` in
  `~/.config/kritarc` while Krita is closed). On Debian/Krita 5.3,
  Krita's embedded Python also needs the system PyQt5 on its path —
  launch with `PYTHONPATH=/usr/lib/python3/dist-packages:$PYTHONPATH krita`
  if the log says “Python cannot find the Qt5 bindings” (autostart does
  this automatically when that directory exists). The bridge retries
  binding every 5 s, so a transient port conflict with another Krita
  instance resolves once that instance exits.
- **Krita export looks one layer stale** — update the installed plug-in
  (`./install.sh` + restart Krita): current versions update the
  node and refresh the projection before exporting/analysing.
- **Headless mode confusion** — GIMP `headless` is true console mode
  (`gimp -i`, works with no DISPLAY). Krita `headless` uses a private
  Xvfb: its offscreen Qt platform crashes on Krita 5.3, so don't set
  `QT_QPA_PLATFORM=offscreen` for the bridge. Use `backends_status`
  to see each backend's configured/recorded mode and display.

## Examples

See [`examples/`](examples/README.md). The current gallery is a fresh
four-engine comparison: [`examples/comparison20/`](examples/comparison20/README.md)
renders the **same 20 prompts in GIMP, Krita, Three.js, and Blender**
(80 images, contact sheets, and per-step timings for every render). The
animation gallery ([`examples/animation5/`](examples/animation5/README.md))
renders **5 animated scenes in Krita, Three.js, and Blender** (15 clips +
native Krita `.kra` files with real keyframes; GIMP has no animation
timeline), with filmstrips and per-step timings.

## Tests

```bash
uv run --with mcp python -m unittest discover -s tests -v
```

Covers framing (partial/chunked/large replies), validation, and autostart
against a fake bridge. For a live check, install the bridge, then call
`gimp_ping` → `create_canvas` → `inspect_canvas` (autostart launches GIMP
for you).

## Web App: KritaGIMP Image Studio

A ready-to-use web application on top of this MCP server — describe an
image, pick a pipeline, and watch each step (with timings) complete:

```bash
./run_app.sh   # uv run … python -m app.main
# open http://127.0.0.1:8765/
```

Pipelines (all 800×600, outputs in `app/outputs/`, gitignored):

| Mode | What happens |
|---|---|
| `gimp` / `krita` | Procedural scene built from your prompt keywords (sunset/night/winter palettes, animals, houses, landscapes, objects) painted natively in GIMP/Krita |
| `generate` | AI generation via an OpenAI-compatible Images API (`IMAGE_API_KEY`/`OPENAI_API_KEY`, `IMAGE_API_BASE_URL`, `IMAGE_MODEL` env vars) |
| `generate+gimp` / `generate+krita` | Generate a base image, then finish it in GIMP/Krita (enhance duplicate layer, saturation/brightness, optional frame + caption) — the fastest route to a polished result |
| `threejs` | Native WebGL 3D scene built and rendered **in the browser** (vendored Three.js, no GIMP/Krita needed): orbit/zoom the scene, capture a PNG of your chosen angle into the gallery |
| `threejs-server` | Same Three.js scenes rendered **headlessly in Node** (headless-gl, Puppeteer/Chrome fallback) — no browser window, ~1s per image. Requires `cd app/three_render && npm install` once |

No provider key handy? Generate with your MCP client's inbuilt image
tool, then upload the file in the app (or pass its path) and choose
GIMP/Krita finish — no generation step runs. Backend: FastAPI +
httpx + Pillow; frontend: dependency-free ES modules in `app/static/`
with live job polling and a recent-creations gallery. App tests:
`uv run --with mcp --with fastapi --with httpx --with pillow --with python-multipart python -m unittest tests.test_app`.

## Project structure

```
kritagimp_mcp/
  server.py            unified MCP server (both backends, modes, autostart)
kritagimp_mcp_server.py  canonical entrypoint (`python kritagimp_mcp_server.py`)
gimp_mcp_server.py       backward-compatible alias entrypoint
bridges/
  gimp/                GIMP 3 plug-in (port 9877)
  krita/               Krita 5 plug-in (port 9878)
install.sh             installs both plug-ins (install_bridge.sh = alias)
app/                   KritaGIMP Image Studio web app (FastAPI + JS frontend, ./run_app.sh)
examples/              fresh comparison gallery: 20 prompts x GIMP/Krita/Three.js/Blender with timings
tests/                 unit tests against a fake bridge
pyproject.toml         package metadata; `pip install .` provides `kritagimp-mcp`
```

## Development: wire protocol

One request per TCP connection: 4-byte big-endian length prefix + UTF-8
JSON (max 64 MiB). Requests: `ping`, `exec_python {code}`,
`list_images {image_id?}`, `export_preview {image_id?, max_dimension?}`,
`export_image {path, image_id?, flatten}`. The GIMP bridge buffers
partial reads per client on GLib's main loop, so payloads over 64 KiB
and slow senders work; execution itself runs on GIMP's main thread (as
the GIMP API requires). The Krita bridge speaks the same protocol on
port 9878 (documents addressed by name via the `document` key instead
of `image_id`), accepting sockets on worker threads and executing every
command on Krita's main (Qt) thread via a queued signal.
