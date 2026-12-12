import bpy, json, math, sys, time

argv = sys.argv[sys.argv.index("--") + 1:]
PRIMS_PATH, ANIM_PATH, FRAMES_DIR = argv[0], argv[1], argv[2]
t_start = time.perf_counter()
prims = json.load(open(PRIMS_PATH))
anim = json.load(open(ANIM_PATH))
N = int(anim["frames"])
FPS = int(anim.get("fps", 12))

bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene
try:
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
except Exception:
    scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 800
scene.render.resolution_y = 600
scene.render.film_transparent = False
try:
    scene.eevee.taa_render_samples = 16
except Exception:
    pass
try:
    scene.view_settings.view_transform = 'Standard'
    scene.view_settings.exposure = 1.0
except Exception:
    pass
scene.render.fps = FPS
scene.frame_start = 1
scene.frame_end = N
scene.render.filepath = FRAMES_DIR.rstrip("/") + "/frame_"
scene.render.image_settings.file_format = 'PNG'
try:
    scene.render.use_file_extension = True
except Exception:
    pass

def _lin(rgb):
    return tuple(min(1.0, max(0.0, v)) ** 2.2 for v in rgb)

def _hex_rgb(h):
    return _lin(tuple(int(h[i:i+2], 16) / 255.0 for i in (1, 3, 5)))

_mats = {}
def mat(hexcol):
    if hexcol not in _mats:
        m = bpy.data.materials.new("M" + hexcol.lstrip("#"))
        m.use_nodes = True
        bsdf = m.node_tree.nodes["Principled BSDF"]
        bsdf.inputs["Base Color"].default_value = (*_hex_rgb(hexcol), 1.0)
        bsdf.inputs["Roughness"].default_value = 0.9
        _mats[hexcol] = m
    return _mats[hexcol]

def X(px): return (px - 400) / 100.0
def Z(py): return (300 - py) / 100.0

def finish(obj, material, layer):
    if material:
        obj.data.materials.append(material)
    obj["_layer"] = layer
    return obj

def prism_poly(pts, depth_y_front, color, layer):
    n = len(pts)
    front = [(X(px), depth_y_front, Z(py)) for px, py in pts]
    back = [(x, depth_y_front + 0.18, z) for (x, _y, z) in front]
    verts = front + back
    faces = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
    for i in range(n):
        j = (i + 1) % n
        faces.append((i, j, j + n, i + n))
    me = bpy.data.meshes.new("Poly")
    me.from_pydata(verts, [], faces)
    me.update()
    ob = bpy.data.objects.new("Poly", me)
    scene.collection.objects.link(ob)
    return finish(ob, mat(color), layer)

def tube(pts, depth_y, color, size, layer):
    cu = bpy.data.curves.new("Line", 'CURVE')
    cu.dimensions = '3D'
    cu.bevel_depth = max(0.015, size / 200.0)
    cu.bevel_resolution = 2
    sp = cu.splines.new('BEZIER')
    sp.bezier_points.add(len(pts) - 1)
    for i, (px, py) in enumerate(pts):
        bp = sp.bezier_points[i]
        bp.co = (X(px), depth_y, Z(py))
        bp.handle_left_type = 'AUTO'
        bp.handle_right_type = 'AUTO'
    ob = bpy.data.objects.new("Line", cu)
    scene.collection.objects.link(ob)
    return finish(ob, mat(color), layer)

world = bpy.data.worlds.new("World")
scene.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (*_lin((0.85, 0.90, 0.95)), 1.0)
bg.inputs[1].default_value = 0.55
bpy.ops.object.light_add(type='SUN', location=(-6, -8, 10))
sun = bpy.context.active_object
sun.data.energy = 2.2
sun.rotation_euler = (math.radians(50), math.radians(10), math.radians(-30))
bpy.ops.object.camera_add(location=(0, -13, 0))
cam = bpy.context.active_object
cam.data.type = 'ORTHO'
cam.data.ortho_scale = 8.6
cam.rotation_euler = (math.radians(90), 0, 0)
scene.camera = cam

t_build0 = time.perf_counter()
n = len(prims)
layer_objects = {}
for idx, prim in enumerate(prims):
    layer, op, args, color, size = prim
    depth_y = (n - idx) * 0.07 - n * 0.035
    objs = []
    if op == "rect":
        x, y, w, h = args
        bpy.ops.mesh.primitive_cube_add(location=(X(x + w / 2), depth_y, Z(y + h / 2)))
        o = bpy.context.active_object
        o.scale = (w / 200.0, 0.09, h / 200.0)
        objs.append(finish(o, mat(color), layer))
    elif op == "ellipse":
        x, y, w, h = args
        bpy.ops.mesh.primitive_uv_sphere_add(location=(X(x + w / 2), depth_y, Z(y + h / 2)), segments=24, ring_count=16)
        o = bpy.context.active_object
        o.scale = (w / 200.0, 0.16, h / 200.0)
        objs.append(finish(o, mat(color), layer))
    elif op == "poly":
        objs.append(prism_poly(args, depth_y - 0.09, color, layer))
    elif op == "line":
        objs.append(tube(args, depth_y, color, size or 4, layer))
    elif op == "grad":
        x, y, w, h = args
        c0, c1 = color
        a = tuple(int(c0[i:i+2], 16) for i in (1, 3, 5))
        b = tuple(int(c1[i:i+2], 16) for i in (1, 3, 5))
        yy = int(y)
        while yy < int(y + h):
            hh = min(16, int(y + h) - yy)
            t = (yy - y) / max(1.0, h - 1)
            col = "#%02x%02x%02x" % tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))
            bpy.ops.mesh.primitive_cube_add(location=(X(x + w / 2), depth_y, Z(yy + hh / 2)))
            o = bpy.context.active_object
            o.scale = (w / 200.0, 0.09, hh / 200.0)
            objs.append(finish(o, mat(col), layer))
            yy += 16
    layer_objects.setdefault(layer, []).extend(objs)

# ---- animation: keyframe per-layer location/scale about the layer pivot ----
def layer_bbox(layer):
    pts = []
    for (ly, op, a, _c, _s) in prims:
        if ly != layer:
            continue
        if op in ("rect", "ellipse", "grad"):
            pts += [(a[0], a[1]), (a[0] + a[2], a[1] + a[3])]
        else:
            pts += [tuple(p) for p in a]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return ((min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0)

for layer, lspec in anim.get("layers", {}).items():
    objs = layer_objects.get(layer, [])
    if not objs:
        continue
    cx, cy = lspec.get("pivot") or layer_bbox(layer)
    pw = (X(cx), Z(cy))
    for o in objs:
        # poly/tube geometry lives in world coords with origin at 0: rebase
        # the origin onto the pivot so scale/translate keyframes pivot right.
        if o.type == 'MESH' and o.data and getattr(o.data, "vertices", None) and tuple(o.location) == (0.0, 0.0, 0.0):
            dy = o.location.y
            for v in o.data.vertices:
                v.co.x -= pw[0]; v.co.z -= pw[1]
            o.data.update()
            o.location = (pw[0], dy, pw[1])
        elif o.type == 'CURVE':
            dy = o.location.y
            for sp in o.data.splines:
                for bp in sp.bezier_points:
                    bp.co.x -= pw[0]; bp.co.z -= pw[1]
                    bp.handle_left.x -= pw[0]; bp.handle_left.z -= pw[1]
                    bp.handle_right.x -= pw[0]; bp.handle_right.z -= pw[1]
            o.location = (pw[0], dy, pw[1])
        base_loc = tuple(o.location)
        base_scale = tuple(o.scale)
        for f in range(N):
            i = f
            dx = (lspec.get("dx") or [0] * N)[i] if i < len(lspec.get("dx") or []) else 0.0
            dyv = (lspec.get("dy") or [0] * N)[i] if i < len(lspec.get("dy") or []) else 0.0
            sx = (lspec.get("sx") or [1] * N)[i] if i < len(lspec.get("sx") or []) else 1.0
            sy = (lspec.get("sy") or [1] * N)[i] if i < len(lspec.get("sy") or []) else 1.0
            o.location = (
                pw[0] + (base_loc[0] - pw[0]) * sx + dx / 100.0,
                base_loc[1],
                pw[1] + (base_loc[2] - pw[1]) * sy - dyv / 100.0,
            )
            o.scale = (base_scale[0] * sx, base_scale[1], base_scale[2] * sy)
            o.keyframe_insert("location", frame=f + 1)
            o.keyframe_insert("scale", frame=f + 1)

# linear interpolation everywhere (baked per-frame keys)
for o in layer_objects.values():
    for ob in o:
        if ob.animation_data and ob.animation_data.action:
            act = ob.animation_data.action
            fcurves = []
            try:
                fcurves = list(act.fcurves)
            except Exception:
                for ly in getattr(act, "layers", []):
                    for st in ly.strips:
                        for cb in getattr(st, "channelbags", []):
                            fcurves += list(cb.fcurves)
            for fc in fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = 'LINEAR'

t_build = time.perf_counter() - t_build0
t0r = time.perf_counter()
bpy.ops.render.render(animation=True)
print(f"TIMING build={t_build:.2f} anim_render={time.perf_counter()-t0r:.2f} script={time.perf_counter()-t_start:.2f}")
