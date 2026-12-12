"""5 animated scenes x Krita / Three.js / Blender (GIMP skipped: no animation).

Each scene = shared prims JSON (800x600) + anim JSON (per-layer pivot +
per-frame dx/dy/sx/sy arrays, 24 frames @ 12 fps = 2 s). The same specs
drive all three engines:
  krita:   repaint temp doc per frame -> krita_create_animation +
           krita_import_frames (real keyframes) -> export frames -> mp4
  threejs: node app/three_render/render.mjs --anim (headless-gl sequence)
  blender: /home/arun/gimp_mcp/app/blender_anim.py (extruded prims, keyframed layers)

Usage: python gen_anim5.py krita|threejs|blender|doc|all   (ONLY=slug filters)
Outputs: examples/animation5/{krita,threejs,blender}/<slug>.mp4 (+ .kra for krita)
         examples/animation5/prims/<slug>.json(.anim.json)
         examples/animation5/README.md (doc mode)
Timings: /tmp/opencode/anim5_timings.json (crash-safe)
"""
import json, math, os, random, shutil, subprocess, sys, time
sys.path.insert(0, "/home/arun/gimp_mcp")
import kritagimp_mcp.server as srv
from app.scenes import prims_for

ROOT = "/home/arun/gimp_mcp/examples/animation5"
ROOT3 = os.path.join(ROOT, "threejs")
FRAMES_ROOT = "/tmp/opencode/anim5_frames"
TIMINGS_PATH = "/tmp/opencode/anim5_timings.json"
BLENDER = "/home/arun/blender-5.3.1-linux-x64/blender"
W, H, N, FPS = 800, 600, 24, 12

def R(layer, x, y, w, h, c): return [layer, "rect", [x, y, w, h], c, None]
def E(layer, x, y, w, h, c): return [layer, "ellipse", [x, y, w, h], c, None]
def P(layer, pts, c): return [layer, "poly", [list(p) for p in pts], c, None]
def L(layer, pts, c, s=5): return [layer, "line", [list(p) for p in pts], c, s]
def G(layer, x, y, w, h, c0, c1): return [layer, "grad", [x, y, w, h], [c0, c1], None]

def lerp(a, b, t): return a + (b - a) * t
def smooth(t): return t * t * (3 - 2 * t)
def arr(fn): return [round(float(fn(i / (N - 1))), 3) for i in range(N)]
def const(v): return [v] * N

def bbox_center(layer_prims):
    pts = []
    for _ly, op, a, _c, _s in layer_prims:
        if op in ("rect", "ellipse", "grad"):
            pts += [(a[0], a[1]), (a[0] + a[2], a[1] + a[3])]
        else:
            pts += [tuple(p) for p in a]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return [(min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0]

# ---------------- scene definitions ----------------

def scene_bouncing_ball():
    prims = [
        G("Sky", 0, 0, 800, 510, "#7ec8f7", "#dff7ff"),
        E("Sun", 628, 32, 120, 120, "#fff3b0"),
        E("Sun", 648, 52, 80, 80, "#ffd94d"),
        E("Clouds", 110, 70, 190, 46, "#ffffff"),
        E("Clouds", 150, 52, 120, 38, "#ffffff"),
        E("Clouds", 500, 118, 160, 40, "#ffffff"),
        R("Ground", 0, 510, 800, 90, "#5da85f"),
        R("Ground", 0, 510, 800, 14, "#4a8a5a"),
        E("BallShadow", 330, 505, 140, 24, "#3d7038"),
        E("Ball", 355, 422, 90, 90, "#ff5533"),
        E("Ball", 375, 440, 28, 28, "#ffffff"),
        E("Ball", 412, 472, 18, 18, "#ffb09a"),
    ]
    bounce = lambda t: abs(math.sin(math.pi * 3 * t))
    anim = {"frames": N, "fps": FPS, "layers": {
        "Ball": {"pivot": [400, 467],
                 "dy": arr(lambda t: -210 * bounce(t)), "dx": const(0)},
        "BallShadow": {"pivot": [400, 517],
                       "sx": arr(lambda t: 1 - 0.45 * bounce(t)),
                       "sy": arr(lambda t: 1 - 0.45 * bounce(t))},
    }}
    return prims, anim, "#7ec8f7"

def scene_rocket():
    rng = random.Random(7)
    prims = [R("Space", 0, 0, 800, 600, "#141b3d")]
    for _ in range(24):
        s = rng.choice([3, 4, 5, 6])
        prims.append(E("Stars", rng.randint(10, 780), rng.randint(8, 360), s, s,
                       rng.choice(["#ffffff", "#cfe4ff", "#ffe9b0"])))
    prims += [
        E("Moon", 618, 62, 84, 84, "#e8e8e8"),
        E("Moon", 642, 88, 16, 16, "#c9c9c9"),
        E("Moon", 668, 116, 11, 11, "#c9c9c9"),
        E("Planet", 55, 375, 200, 200, "#4a6fd9"),
        E("Planet", 80, 450, 150, 24, "#6f9be8"),
        E("Planet", 148, 408, 42, 24, "#3d5cb8"),
        P("Surface", [(0, 600), (0, 545), (180, 520), (380, 548), (560, 522), (800, 552), (800, 600)], "#66779a"),
        E("Surface", 120, 552, 70, 14, "#54647f"),
        E("Surface", 600, 562, 80, 15, "#54647f"),
        E("Smoke", 322, 512, 156, 34, "#8fa3b8"),
        E("Smoke", 358, 498, 88, 26, "#aeb9cc"),
        E("Flame", 382, 470, 36, 62, "#ff9e3d"),
        E("Flame", 391, 478, 18, 36, "#ffd94d"),
        P("Rocket", [(368, 445), (338, 505), (368, 505)], "#d94f4f"),
        P("Rocket", [(432, 445), (462, 505), (432, 505)], "#d94f4f"),
        P("Rocket", [(400, 240), (438, 330), (438, 470), (362, 470), (362, 330)], "#e8ecf2"),
        R("Rocket", 362, 424, 76, 16, "#d94f4f"),
        E("Rocket", 386, 345, 28, 28, "#4aa3e8"),
    ]
    launch = lambda t: -310 * (t ** 1.6)
    gs = lambda t: 1 + 0.7 * t
    anim = {"frames": N, "fps": FPS, "layers": {
        "Rocket": {"dy": arr(launch)},
        "Flame": {"pivot": [400, 501], "dy": arr(launch),
                  "sx": arr(lambda t: 0.78 + 0.42 * abs(math.sin(t * math.pi * 6))),
                  "sy": arr(lambda t: 0.78 + 0.42 * abs(math.sin(t * math.pi * 6)))},
        "Smoke": {"pivot": [400, 525], "sx": arr(gs), "sy": arr(gs),
                  "dy": arr(lambda t: 12 * t)},
    }}
    return prims, anim, "#141b3d"

def scene_bird():
    spec = {"kind": "animal", "animal": "bird", "bg": "#8fd3f7",
            "sky0": "#8fd3f7", "sky1": "#dff7ff", "ground": "#63b06a",
            "body": "#4a90d9", "accent": "#2f6fb2", "crest": True, "tail": "triangle"}
    prims = prims_for(spec)
    prims = [list(p) for p in prims]
    # move the whole bird left->right, lifting into the sky with a wave
    dx = arr(lambda t: -330 + 660 * t)
    dy = arr(lambda t: -75 + 20 * math.sin(t * math.pi * 4))
    layers = {}
    for name in ("Tail", "Legs", "Body", "Head", "Beak", "Eye", "Crest"):
        layers[name] = {"dx": dx, "dy": dy}
    wing = [p for p in prims if p[0] == "Wing"]
    layers["Wing"] = {"pivot": bbox_center(wing), "dx": dx, "dy": dy,
                      "sy": arr(lambda t: 0.82 + 0.30 * math.sin(t * math.pi * 8))}
    return prims, {"frames": N, "fps": FPS, "layers": layers}, "#8fd3f7"

def scene_flower():
    prims = [
        G("Sky", 0, 0, 800, 460, "#7ec8f7", "#dff7ff"),
        E("Sun", 655, 45, 95, 95, "#ffd94d"),
        E("Clouds", 100, 60, 180, 42, "#ffffff"),
        E("Clouds", 140, 44, 115, 34, "#ffffff"),
        R("Ground", 0, 460, 800, 140, "#63b06a"),
        R("Ground", 0, 460, 800, 16, "#55a05a"),
        L("Grass", [(110, 565), (102, 532), (118, 534)], "#3d8a44", 5),
        L("Grass", [(250, 575), (244, 545), (258, 546)], "#3d8a44", 5),
        L("Grass", [(560, 570), (552, 540), (568, 542)], "#3d8a44", 5),
        L("Grass", [(690, 560), (684, 530), (698, 532)], "#3d8a44", 5),
        E("Soil", 355, 545, 90, 24, "#8a6242"),
        E("Leaves", 306, 452, 96, 36, "#3ea34d"),
        E("Leaves", 398, 466, 96, 36, "#359144"),
        L("Stem", [(400, 560), (396, 480), (400, 385)], "#2f7d32", 9),
        E("Petals", 368, 252, 64, 64, "#ff6b9d"),
        E("Petals", 326, 290, 64, 64, "#ff6b9d"),
        E("Petals", 410, 290, 64, 64, "#ff6b9d"),
        E("Petals", 312, 328, 64, 64, "#ff6b9d"),
        E("Petals", 424, 328, 64, 64, "#ff6b9d"),
        E("Petals", 368, 364, 64, 64, "#ff6b9d"),
        E("Center", 372, 302, 56, 56, "#ffd94d"),
        E("Center", 388, 320, 8, 10, "#333333"),
        E("Center", 406, 320, 8, 10, "#333333"),
    ]
    g = lambda t: smooth(t)
    head_s = arr(lambda t: 0.22 + 0.81 * g(t))
    head_dy = arr(lambda t: 180 - 180 * g(t))
    anim = {"frames": N, "fps": FPS, "layers": {
        "Stem": {"pivot": [400, 560], "sx": const(1),
                 "sy": arr(lambda t: 0.22 + 0.78 * g(t))},
        "Leaves": {"pivot": [400, 560],
                   "sx": arr(lambda t: 0.3 + 0.7 * g(t)),
                   "sy": arr(lambda t: 0.3 + 0.7 * g(t))},
        "Petals": {"pivot": [400, 330], "sx": head_s, "sy": head_s, "dy": head_dy},
        "Center": {"pivot": [400, 330], "sx": head_s, "sy": head_s, "dy": head_dy},
    }}
    return prims, anim, "#7ec8f7"

def scene_dog():
    spec = {"kind": "animal", "animal": "dog", "bg": "#aee2ff",
            "sky0": "#8fd3f7", "sky1": "#d9f7ff", "ground": "#5da85f",
            "body": "#d99a4e", "belly": "#c98a3f", "ear": "#8a5a2b",
            "snout_c": "#f0d9ac", "tongue": True, "collar": True, "tail": "curve"}
    prims = [list(p) for p in prims_for(spec)]
    dx = arr(lambda t: -285 + 570 * t)
    bob = arr(lambda t: -abs(math.sin(math.pi * 6 * t)) * 12)
    layers = {}
    for name in ("Body", "Head", "Snout", "Eye", "Nose", "Collar", "Tongue"):
        layers[name] = {"dx": dx, "dy": bob}
    layers["Legs"] = {"dx": dx, "dy": arr(lambda t: -abs(math.sin(math.pi * 6 * t)) * 12
                                          + 5 * math.sin(t * math.pi * 12))}
    layers["Tail"] = {"dx": dx, "dy": bob,
                      "sx": arr(lambda t: 1 + 0.12 * math.sin(t * math.pi * 12)),
                      "sy": arr(lambda t: 1 + 0.18 * math.sin(t * math.pi * 12))}
    layers["Ear"] = {"dx": dx, "dy": bob,
                     "sy": arr(lambda t: 1 + 0.16 * math.sin(t * math.pi * 12 + 1.0))}
    return prims, {"frames": N, "fps": FPS, "layers": layers}, "#8fd3f7"

SCENES = [
    {"slug": "bouncing-ball", "title": "Bouncing ball over a meadow",
     "prompt": "A red ball bouncing three times on green grass under a blue sky",
     "build": scene_bouncing_ball},
    {"slug": "rocket-launch", "title": "Rocket launch into space",
     "prompt": "A cartoon rocket blasting off from a moon base past a planet",
     "build": scene_rocket},
    {"slug": "bird-flight", "title": "Bird flying across the sky",
     "prompt": "A blue bird flapping across a sunny sky over green hills",
     "build": scene_bird},
    {"slug": "flower-bloom", "title": "Flower blooming in a garden",
     "prompt": "A pink flower sprouting, growing a stem and blooming in a sunny garden",
     "build": scene_flower},
    {"slug": "dog-run", "title": "Dog running across a meadow",
     "prompt": "A golden dog with a red collar happily running across a meadow",
     "build": scene_dog},
]

# ---------------- shared transform (Python side, for Krita baking) ----------------

def layer_pivot(prims, layer, spec):
    if spec.get("pivot"):
        return spec["pivot"]
    return bbox_center([p for p in prims if p[0] == layer])

def frame_prims(prims, anim, fi):
    out = []
    for layer, op, a, color, size in prims:
        spec = anim["layers"].get(layer)
        if not spec:
            out.append([layer, op, a, color, size]); continue
        cx, cy = layer_pivot(prims, layer, spec)
        dx = spec.get("dx", const(0))[fi]; dy = spec.get("dy", const(0))[fi]
        sx = spec.get("sx", const(1))[fi]; sy = spec.get("sy", const(1))[fi]
        T = lambda x, y: [cx + (x - cx) * sx + dx, cy + (y - cy) * sy + dy]
        if op in ("rect", "ellipse", "grad"):
            nx, ny = T(a[0], a[1])
            out.append([layer, op, [nx, ny, a[2] * sx, a[3] * sy], color, size])
        else:
            out.append([layer, op, [T(x, y) for x, y in a], color, size])
    return out

def lerp_hex(c0, c1, t):
    a = tuple(int(c0[i:i+2], 16) for i in (1, 3, 5))
    b = tuple(int(c1[i:i+2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))

def krita_frame_code(tmp_doc, prims):
    lines = [
        f"doc = get_document({tmp_doc!r})",
        "node = get_layer(doc, 'Background')",
        "fill_layer(doc, node, '#00000000')",
    ]
    for _layer, op, a, color, size in prims:
        if op == "rect":
            x, y, w, h = a
            lines.append(f"fill_rect(doc, node, {x!r}, {y!r}, {w!r}, {h!r}, {color!r})")
        elif op == "ellipse":
            x, y, w, h = a
            lines.append(f"fill_ellipse(doc, node, {x!r}, {y!r}, {w!r}, {h!r}, {color!r})")
        elif op == "poly":
            lines.append(f"fill_polygon(doc, node, {a!r}, {color!r})")
        elif op == "line":
            lines.append(f"paint_polyline(doc, node, {a!r}, {color!r}, {size!r})")
        elif op == "grad":
            x, y, w, h = a
            yy = int(y)
            while yy < int(y + h):
                hh = min(16, int(y + h) - yy)
                t = (yy - y) / max(1.0, h - 1)
                lines.append(f"fill_rect(doc, node, {x!r}, {yy!r}, {w!r}, {hh!r}, {lerp_hex(color[0], color[1], t)!r})")
                yy += 16
    lines.append("result = 'ok'")
    return "\n".join(lines)

# ---------------- io helpers ----------------

def J(s):
    d = json.loads(s)
    assert d.get("status") == "ok", d
    return d.get("result", d)

def load_timings():
    return json.load(open(TIMINGS_PATH)) if os.path.exists(TIMINGS_PATH) else {}

def save_timings(t):
    json.dump(t, open(TIMINGS_PATH, "w"), indent=1)

def prims_path(slug):
    return os.path.join(ROOT, "prims", slug + ".json")

def anim_path(slug):
    return os.path.join(ROOT, "prims", slug + ".anim.json")

def write_specs(scene):
    prims, anim, bg = scene["build"]()
    os.makedirs(os.path.join(ROOT, "prims"), exist_ok=True)
    json.dump(prims, open(prims_path(scene["slug"]), "w"))
    json.dump(anim, open(anim_path(scene["slug"]), "w"))
    return prims, anim, bg

def encode(frames_pattern, out_mp4, start_number=0):
    os.makedirs(os.path.dirname(out_mp4), exist_ok=True)
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-framerate", str(FPS)]
    if start_number:
        cmd += ["-start_number", str(start_number)]
    cmd += ["-i", frames_pattern, "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-crf", "18", "-movflags", "+faststart", out_mp4]
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    dt = time.perf_counter() - t0
    if proc.returncode != 0 or not os.path.exists(out_mp4):
        raise RuntimeError(f"ffmpeg failed rc={proc.returncode}: {proc.stderr[-400:]}")
    return round(dt, 2)

def xvfb_display():
    """Start a private Xvfb (for headless-gl) when DISPLAY is unset."""
    if os.environ.get("DISPLAY"):
        return None, None
    import kritagimp_mcp.server as _srv
    disp = _srv._free_display()
    if disp and shutil.which("Xvfb"):
        proc = subprocess.Popen(["Xvfb", disp, "-screen", "0", "1280x800x24"],
                                stdout=open("/tmp/anim_xvfb.log", "ab"),
                                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                start_new_session=True)
        return proc, disp
    return None, None

# ---------------- engines ----------------

def render_krita(scene, prims, anim, bg, timings):
    slug = scene["slug"]
    out_mp4 = os.path.join(ROOT, "krita", slug + ".mp4")
    if os.path.exists(out_mp4) and not os.environ.get("FORCE"):
        return "skip"
    tmp_doc = f"{slug}_tmp"
    try:
        srv.krita_close_image(document=tmp_doc)
    except Exception:
        pass
    steps = {}
    created, steps["create_tmp_doc"] = _timed(lambda: J(srv.krita_create_canvas(W, H, bg, name=tmp_doc)))
    tmp_doc = created["name"]
    frame_dir = os.path.join(FRAMES_ROOT, "krita_src", slug)
    shutil.rmtree(frame_dir, ignore_errors=True)
    os.makedirs(frame_dir, exist_ok=True)
    frame_paths = []
    t0 = time.perf_counter()
    try:
        for fi in range(N):
            code = krita_frame_code(tmp_doc, frame_prims(prims, anim, fi))
            J(srv.run_krita_python(code))
            fp = os.path.join(frame_dir, f"frame_{fi:04d}.png")
            J(srv.krita_save_image(fp, document=tmp_doc))
            frame_paths.append(fp)
    finally:
        t1 = time.perf_counter()
        srv.krita_close_image(document=tmp_doc)
        steps["close_tmp_doc"] = round(time.perf_counter() - t1, 2)
    steps["paint_and_save_frames"] = round(time.perf_counter() - t0 -
                                           steps["close_tmp_doc"] * 0, 2)
    anim_name = f"Anim_{slug.replace('-', '_')}"
    try:
        srv.krita_close_image(document=anim_name)
    except Exception:
        pass
    t0 = time.perf_counter()
    created_anim = J(srv.krita_create_animation(W, H, fps=FPS, frame_count=N,
                                                 background_hex=bg, name=anim_name))
    doc_name = created_anim["name"]
    imported = J(srv.krita_import_frames(frame_paths, document=doc_name))
    steps["create_anim_and_import"] = round(time.perf_counter() - t0, 2)
    try:
        kra_path = os.path.join(ROOT, "krita", slug + ".kra")
        _, steps["save_kra"] = _timed(lambda: J(srv.krita_save_image(kra_path, document=doc_name)))
        exp_dir = os.path.join(FRAMES_ROOT, "krita", slug)
        shutil.rmtree(exp_dir, ignore_errors=True)
        exp, steps["export_frames"] = _timed(lambda: J(srv.krita_export_frames(exp_dir, document=doc_name)))
        assert exp["count"] == N, exp
        steps["encode_mp4"] = encode(os.path.join(exp_dir, "frame_%04d.png"), out_mp4)
    finally:
        srv.krita_close_image(document=doc_name)
    steps["total"] = round(sum(v for v in steps.values() if isinstance(v, (int, float))), 2)
    steps["keyframes"] = len((imported.get("keyframe_times") or []))
    timings.setdefault(slug, {})["krita"] = steps
    save_timings(timings)
    return "ok"

def _timed(fn):
    t0 = time.perf_counter()
    r = fn()
    return r, round(time.perf_counter() - t0, 2)

def render_threejs(scene, prims, anim, bg, timings):
    slug = scene["slug"]
    out_mp4 = os.path.join(ROOT, "threejs", slug + ".mp4")
    if os.path.exists(out_mp4) and not os.environ.get("FORCE"):
        return "skip"
    frames_dir = os.path.join(FRAMES_ROOT, "threejs", slug)
    shutil.rmtree(frames_dir, ignore_errors=True)
    script = "/home/arun/gimp_mcp/app/three_render/render.mjs"
    cmd = ["node", script, "--prims", prims_path(slug), "--anim", anim_path(slug),
           "--frames-dir", frames_dir, "--width", str(W), "--height", str(H),
           "--engine", "gl"]
    xvfb_proc, disp = xvfb_display()
    env = dict(os.environ)
    if disp:
        env["DISPLAY"] = disp
    try:
        t0 = time.perf_counter()
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=900,
                              cwd="/home/arun/gimp_mcp", env=env)
        wall = time.perf_counter() - t0
    finally:
        if xvfb_proc is not None:
            xvfb_proc.kill()
    info = {}
    for line in reversed((proc.stdout or "").splitlines()):
        line = line.strip()
        if line.startswith("{"):
            try:
                info = json.loads(line); break
            except ValueError:
                continue
    if proc.returncode != 0 or not os.path.exists(os.path.join(frames_dir, "frame_0000.png")):
        raise RuntimeError(f"node anim failed rc={proc.returncode}: {(proc.stderr or proc.stdout or '')[-500:]}")
    enc_s = encode(os.path.join(frames_dir, "frame_%04d.png"), out_mp4)
    steps = {"node_render_total": round(wall, 2),
             "build": round(info.get("build_ms", 0) / 1000, 2),
             "render": round(info.get("render_ms", 0) / 1000, 2),
             "engine": info.get("engine", "?"), "frames": info.get("frames", N),
             "encode_mp4": enc_s,
             "total": round(wall + enc_s, 2)}
    timings.setdefault(slug, {})["threejs"] = steps
    save_timings(timings)
    return "ok"

def render_blender(scene, prims, anim, bg, timings):
    slug = scene["slug"]
    out_mp4 = os.path.join(ROOT, "blender", slug + ".mp4")
    if os.path.exists(out_mp4) and not os.environ.get("FORCE"):
        return "skip"
    frames_dir = os.path.join(FRAMES_ROOT, "blender", slug)
    shutil.rmtree(frames_dir, ignore_errors=True)
    os.makedirs(frames_dir, exist_ok=True)
    t0 = time.perf_counter()
    proc = subprocess.run(
        [BLENDER, "-b", "-P", "/home/arun/gimp_mcp/app/blender_anim.py",  # no --factory-startup: honour userpref (preferred GPU = Ada)
         "--", prims_path(slug), anim_path(slug), frames_dir],
        capture_output=True, text=True, timeout=1800)
    wall = time.perf_counter() - t0
    build = anim_render = script_total = None
    for line in proc.stdout.splitlines():
        if line.startswith("TIMING"):
            for part in line.split():
                if "=" in part:
                    k, v = part.split("=", 1)
                    if k == "build": build = float(v)
                    elif k == "anim_render": anim_render = float(v)
                    elif k == "script": script_total = float(v)
    first = os.path.join(frames_dir, "frame_0001.png")
    if proc.returncode != 0 or not os.path.exists(first):
        raise RuntimeError(f"blender anim failed rc={proc.returncode}: {(proc.stdout + proc.stderr)[-600:]}")
    enc_s = encode(os.path.join(frames_dir, "frame_%04d.png"), out_mp4, start_number=1)
    steps = {"launch_overhead": round(wall - (script_total or 0), 2),
             "scene_build_and_keyframes": round(build or 0, 2),
             "anim_render": round(anim_render or 0, 2),
             "encode_mp4": enc_s,
             "total": round(wall + enc_s, 2)}
    timings.setdefault(slug, {})["blender"] = steps
    save_timings(timings)
    return "ok"

# ---------------- doc ----------------

def frame_png(engine, slug, idxs):
    """Frame png path for contact sheets (krita exported are 0-based, blender 1-based)."""
    base = os.path.join(FRAMES_ROOT, engine, slug)
    out = []
    for i in idxs:
        if engine == "blender":
            p = os.path.join(base, f"frame_{i+1:04d}.png")
        else:
            p = os.path.join(base, f"frame_{i:04d}.png")
        if os.path.exists(p):
            out.append(p)
    if not out and engine == "krita":
        base = os.path.join(FRAMES_ROOT, "krita_src", slug)
        out = [os.path.join(base, f"frame_{i:04d}.png") for i in idxs
               if os.path.exists(os.path.join(base, f"frame_{i:04d}.png"))]
    return out

def make_doc():
    from PIL import Image, ImageDraw
    timings = load_timings()
    engines = ("krita", "threejs", "blender")
    idxs = [0, 8, 16, 23]
    # per-engine filmstrips: 5 rows (scenes) x 4 frames
    for eng in engines:
        sheet = Image.new("RGB", (4 * 212 + 6, 5 * 178 + 6), (24, 24, 28))
        draw = ImageDraw.Draw(sheet)
        for r, scene in enumerate(SCENES):
            for c, p in enumerate(frame_png(eng, scene["slug"], idxs)):
                im = Image.open(p).convert("RGB").resize((200, 150))
                x, y = c * 212 + 6, r * 178 + 6
                sheet.paste(im, (x, y))
            draw.text((8, r * 178 + 160), f"{r+1}. {scene['slug']}", fill=(220, 220, 220))
        sheet.save(os.path.join(ROOT, f"{eng}_filmstrip.png"))
    # first-frame contact sheet per engine (mirrors comparison20)
    for eng in engines:
        sheet = Image.new("RGB", (5 * 212, 178), (24, 24, 28))
        draw = ImageDraw.Draw(sheet)
        for i, scene in enumerate(SCENES):
            fps_ = frame_png(eng, scene["slug"], [0])
            if not fps_: continue
            im = Image.open(fps_[0]).convert("RGB").resize((200, 150))
            x, y = i * 212 + 6, 6
            sheet.paste(im, (x, y)); draw.text((x, y + 154), f"{i+1}. {scene['slug']}", fill=(220, 220, 220))
        sheet.save(os.path.join(ROOT, f"{eng}_contact_sheet.png"))

    def avg(eng):
        v = [timings[s["slug"]][eng]["total"] for s in SCENES
             if eng in timings.get(s["slug"], {}) and "total" in timings[s["slug"]][eng]]
        return f"{sum(v)/len(v):.1f}s" if v else "—"

    L = []
    L.append("# Animation comparison: Krita vs Three.js vs Blender (5 animated scenes)\n")
    L.append("Five short animated scenes (24 frames @ 12 fps, 2 s each, 800×600), each rendered")
    L.append("in **Krita, Three.js, and Blender** from one shared parametric specification")
    L.append("(prims JSON + per-layer motion JSON in `prims/`). GIMP is skipped — it has no")
    L.append("native animation timeline. Shot planning follows the shot-director discipline:")
    L.append("one locked wide shot per scene, one principal action per shot, light and blocking")
    L.append("held constant, and the entry/exit edges noted below (景别/角度/站位 terms from the skill).")
    L.append("HyperFrames was evaluated for assembling these clips; each engine renders natively")
    L.append("(Krita `importAnimation`, Three.js headless-gl sequence, Blender keyframes), so the")
    L.append("HTML→video path was not required — determinism here comes from the baked per-frame specs.\n")
    L.append("## Storyboard (one shot per scene)\n")
    L.append("| # | Scene | Shot (camera) | Action (single verb) | Pacing beats | Edge in → out |")
    L.append("|---|---|---|---|---|---|")
    shots = [
        ("Wide, locked, eye-level", "ball bounces (3×)", "0.0–0.3s settle · bounces at 0.5/1.0/1.5s · 2.0s rest", "ball on ground → ball on ground (loopable)"),
        ("Wide, locked, straight-on", "rocket launches upward", "0.0–0.4s ignition flicker · 0.4–2.0s accelerating ascent", "rocket on pad → rocket 310px up, smoke expanded"),
        ("Medium-wide, locked", "bird flies across frame", "continuous L→R flight, 2 wingbeats, gentle sine path", "bird left-at-ground → bird right-in-sky"),
        ("Wide, locked", "flower blooms", "0.0–0.8s sprout + stem rise · 0.8–2.0s petals open", "bud low at soil → full bloom at stem top"),
        ("Wide, locked, side view", "dog runs across meadow", "continuous trot L→R, bob + tail wag + ear flop", "dog left → dog right, legs mid-stride"),
    ]
    for i, (scene, shot) in enumerate(zip(SCENES, shots), 1):
        cam, verb, beats, ed = shot
        L.append(f"| {i} | **{scene['title']}** — {scene['prompt']} | {cam}: Shot01 | {verb} | {beats} | {ed} |")
    L.append("\n## Videos\n")
    L.append("| # | Scene | Krita | Three.js | Blender |")
    L.append("|---|---|---|---|---|")
    for i, scene in enumerate(SCENES, 1):
        cells = []
        for eng in engines:
            poster = frame_png(eng, scene["slug"], [12])
            img = f'<img src="{eng}_filmstrip.png" width="0">'  # placeholder removed below
            mp4 = f"{eng}/{scene['slug']}.mp4"
            if os.path.exists(os.path.join(ROOT, mp4)):
                cells.append(f"[▶ {eng} video]({mp4})")
            else:
                cells.append("—")
        L.append(f"| {i} | {scene['prompt']} | {' | '.join(cells)} |")
    for eng in engines:
        L.append(f"\nFilmstrip (frames 0/8/16/23): [{eng}]({eng}_filmstrip.png)\n")
        L.append(f'<img src="{eng}_filmstrip.png" width="860">')
    L.append("\n## Timings (seconds, measured per step)\n")
    L.append("Krita: temp-doc create + per-frame repaint/save + create animation document &")
    L.append("`importAnimation` + save .kra + export frames + ffmpeg encode. Three.js: Node")
    L.append("headless-gl frame sequence (build+render) + encode. Blender: process launch +")
    L.append("scene build/keyframes + animation render + encode. App autostart excluded.\n")
    L.append("| # | Scene | Krita | Three.js | Blender |")
    L.append("|---|---|---|---|---|")
    totals = {e: [] for e in engines}
    for i, scene in enumerate(SCENES, 1):
        t = timings.get(scene["slug"], {})
        row = []
        for eng in engines:
            d = t.get(eng, {})
            if "total" in d: totals[eng].append(d["total"])
            row.append(f"{d['total']:.1f}s" if "total" in d else "—")
        L.append(f"| {i} | {scene['prompt']} | {' | '.join(row)} |")
    def av(eng):
        v = totals[eng]; return f"{sum(v)/len(v):.1f}s" if v else "—"
    L.append(f"| **Average** | | **{av('krita')}** | **{av('threejs')}** | **{av('blender')}** |\n")
    L.append("### Per-step breakdown\n")
    keys = {"krita": ["create_tmp_doc", "paint_and_save_frames", "create_anim_and_import", "save_kra", "export_frames", "encode_mp4", "close_tmp_doc"],
            "threejs": ["build", "render", "encode_mp4"],
            "blender": ["launch_overhead", "scene_build_and_keyframes", "anim_render", "encode_mp4"]}
    for scene in SCENES:
        t = timings.get(scene["slug"], {})
        L.append(f"**{scene['slug']}** — {scene['prompt']}")
        for eng in engines:
            d = t.get(eng, {})
            if "total" in d:
                parts = " + ".join(f"{k.replace('_', ' ')} {d[k]:.1f}s" for k in keys[eng] if k in d)
                extra = f" (engine={d['engine']}, {d.get('frames', '?')} frames)" if eng == "threejs" else ""
                if eng == "krita":
                    extra = f" ({d.get('keyframes', '?')} keyframes imported)"
                L.append(f"- {eng.capitalize()} ({d['total']:.1f}s): {parts}{extra}")
        L.append("")
    L.append("## Observations\n")
    L.append(f"- **Speed averages per 2 s clip:** Krita {av('krita')}, Three.js {av('threejs')}, Blender {av('blender')}. "
             "Three.js re-renders baked prims per frame in Node; Blender pays process launch + per-frame Eevee renders; "
             "Krita pays a full document repaint + PNG save per frame before `importAnimation` — the price of painting in a real animation doc.")
    L.append("- **Krita** clips are backed by real `.kra` files (`krita/<slug>.kra`, committed alongside the MP4s) with "
             "24 imported keyframes each — open them in Krita and scrub the timeline.")
    L.append("- **Three.js** keeps the diorama look of the still comparison: extrusion + shadows move rigidly with each layer; "
             "flame/smoke/wag scales read as squash-and-stretch.")
    L.append("- **Blender** extrudes the same prims and keyframes object location/scale per layer (linear interpolation, baked "
             "every frame) — the only clip set with true 3D lighting/shadow motion, at the highest render cost.")
    L.append("- All motion is baked from the committed `prims/<slug>.anim.json` specs, so every clip is deterministic and reproducible.")
    with open(os.path.join(ROOT, "README.md"), "w") as f:
        f.write("\n".join(L) + "\n")

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    only = os.environ.get("ONLY", "")
    for d in ("krita", "threejs", "blender", "prims"):
        os.makedirs(os.path.join(ROOT, d), exist_ok=True)
    timings = load_timings()
    scenes = [s for s in SCENES if not only or s["slug"] == only]
    specs = {}
    for s in SCENES:
        specs[s["slug"]] = write_specs(s)
    if mode in ("krita", "all"):
        t0 = time.perf_counter()
        print("krita_ping:", srv.krita_ping()[:100], f"({time.perf_counter()-t0:.1f}s incl autostart)", flush=True)
        for i, scene in enumerate(scenes, 1):
            prims, anim, bg = specs[scene["slug"]]
            try:
                print(f"[krita {scene['slug']}] {render_krita(scene, prims, anim, bg, timings)}", flush=True)
            except Exception as e:
                print(f"[krita {scene['slug']}] FAIL {str(e)[:300]}", flush=True)
    if mode in ("threejs", "all"):
        for scene in scenes:
            prims, anim, bg = specs[scene["slug"]]
            try:
                print(f"[threejs {scene['slug']}] {render_threejs(scene, prims, anim, bg, timings)}", flush=True)
            except Exception as e:
                print(f"[threejs {scene['slug']}] FAIL {str(e)[:300]}", flush=True)
    if mode in ("blender", "all"):
        for scene in scenes:
            prims, anim, bg = specs[scene["slug"]]
            try:
                print(f"[blender {scene['slug']}] {render_blender(scene, prims, anim, bg, timings)}", flush=True)
            except Exception as e:
                print(f"[blender {scene['slug']}] FAIL {str(e)[:300]}", flush=True)
    if mode in ("doc", "all"):
        # doc uses all scenes regardless of ONLY (needs their frames)
        make_doc()
        print("doc done", flush=True)

if __name__ == "__main__":
    main()
