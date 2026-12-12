"""Slim prims/emitters for trio generation (subset of the original 50-prompt generator)."""
import math, random

W, H = 800, 600
ROOT = "/home/arun/gimp_mcp/examples/comparison"

def R(layer, x, y, w, h, c): return (layer, "rect", (x, y, w, h), c, None)
def E(layer, x, y, w, h, c): return (layer, "ellipse", (x, y, w, h), c, None)
def P(layer, pts, c): return (layer, "poly", pts, c, None)
def L(layer, pts, c, size=4): return (layer, "line", pts, c, size)
def G(layer, x, y, w, h, c0, c1): return (layer, "grad", (x, y, w, h), (c0, c1), None)

def tree_prims(x, base_y, s, canopy, trunk="#6d4c2f", apples=None, layer="Trees"):
    prims = [P(layer, [(x-16*s, base_y), (x+16*s, base_y), (x+9*s, base_y-150*s), (x-9*s, base_y-150*s)], trunk),
             L(layer, [(x, base_y-120*s), (x-80*s, base_y-200*s)], trunk, 14*s),
             L(layer, [(x, base_y-130*s), (x+85*s, base_y-210*s)], trunk, 13*s)]
    for dx, dy, w, h, c in [(0,-250,230,160,canopy), (-95,-205,170,130,canopy),
                            (95,-210,175,135,canopy), (-40,-305,180,120,canopy), (55,-300,165,115,canopy)]:
        prims.append(E(layer, x+dx*s-w*s/2, base_y+dy*s-h*s/2, w*s, h*s, c))
    if apples:
        for dx, dy in apples:
            prims.append(E(layer, x+dx*s-7, base_y+dy*s-7, 14, 14, "#e53935"))
    return prims

def cloud_prims(layer="Clouds", spots=((620,80,170,44),(150,120,180,48),(430,60,140,38)), c="#ffffff"):
    out = []
    for x, y, w, h in spots:
        out.append(E(layer, x, y, w, h, c))
        out.append(E(layer, x+w*0.25, y-h*0.35, w*0.55, h*0.8, c))
    return out

def birds_prims(layer="Birds", spots=((300,140),(360,115),(560,180)), c="#33415e"):
    return [L(layer, [(x,y),(x+16,y-9),(x+32,y)], c, 3) for x, y in spots]

def b_landscape(s):
    p = [G("Sky", 0, 0, W, 430, s["sky0"], s["sky1"])]
    if s.get("stars"):
        rng = random.Random(s.get("seed", 1))
        for _ in range(70):
            p.append(E("Stars", rng.uniform(0,790), rng.uniform(0,240), 3, 3, "#ffffff"))
    sx, sy, sd, sc = s["sun"]
    p.append(E("Sun", sx-sd*1.7, sy-sd*1.7, sd*3.4, sd*3.4, s.get("glow", "#ffffff")))
    p.append(E("Sun", sx-sd//2, sy-sd//2, sd, sd, sc))
    p += cloud_prims(c=s.get("cloud_c", "#ffffff"))
    if s.get("mountains"):
        peaks = s["mountains"]
        pts = [(0, 430)] + peaks + [(800, 430)]
        p.append(P("Mountains", pts, s.get("mountain_c", "#7a86b8")))
        if s.get("snow"):
            for (px, py) in peaks[::2]:
                if 350 < py < 430:
                    p.append(P("Mountains", [(px-16,py+20),(px,py),(px+16,py+20),(px+7,py+16),(px,py+22),(px-7,py+16)], "#f4f6ff"))
    if s.get("hills"):
        p.append(E("Hills", -150, 360, 500, 180, s["hills"]))
        p.append(E("Hills", 480, 380, 480, 170, s["hills"]))
    if s.get("lake"):
        p.append(G("Lake", 0, 425, W, 175, s["lake"][0], s["lake"][1]))
        rng = random.Random(s.get("seed", 2))
        for _ in range(36):
            y = rng.uniform(440, 585)
            x = sx + rng.uniform(-1, 1) * (30 + (y-430)/170*120)
            w = rng.uniform(14, 46)
            p.append(L("Reflection", [(x-w/2, y), (x+w/2, y)], s.get("reflection", "#ffd27a"), 3))
    elif s.get("island"):
        p.append(E("Sea", 0, 425, W, 175, s["lake"][0]))
        p.append(E("Island", 250, 470, 320, 70, "#eed9a4"))
    else:
        p.append(R("Ground", 0, 425, W, 175, s["ground"]))
        if s.get("dunes"):
            p.append(E("Ground", -100, 400, 420, 110, s["dunes"][0]))
            p.append(E("Ground", 480, 420, 420, 100, s["dunes"][1]))
    if s.get("tree"):
        p += tree_prims(s["tree"][0], s["tree"][1], s["tree"][2], s.get("tree_c", "#2f7d32"),
                        apples=[(-60,-260),(30,-300),(80,-220)] if s.get("apples") else None)
    if s.get("birds"):
        p += birds_prims()
    if s.get("flowers"):
        rng = random.Random(s.get("seed", 4))
        for c in ("#ffffff", "#ffd94d", "#ff9ecb"):
            for _ in range(7):
                p.append(E("Flowers", rng.uniform(20,770), rng.uniform(450,580), 13, 13, c))
    return p

def b_animal(s):
    kind = s["animal"]
    p = [G("Sky", 0, 0, W, 440, s["sky0"], s["sky1"]),
         R("Ground", 0, 430, W, 170, s["ground"])]
    if kind == "fish":
        p += [L("Seaweed", [(90,600),(70,500),(105,420)], "#2e8b6e", 9),
              L("Seaweed", [(720,600),(745,510),(715,435)], "#2e8b6e", 9),
              E("Pebbles", 60, 575, 60, 22, "#8fa3b8"), E("Pebbles", 660, 580, 80, 20, "#8fa3b8")]
        p.append(E("Fish", 265, 255, 300, 175, s["body"]))
        p.append(P("Fish", [(290,330),(185,245),(185,435)], s["accent"]))
        p.append(E("Fish", 380, 228, 90, 45, s["accent"]))
        p.append(E("Fish", 345, 275, 24, 130, "#ffffff"))
        p.append(E("Fish", 415, 275, 24, 130, "#ffffff"))
        p.append(E("Fish", 490, 320, 26, 26, "#ffffff"))
        p.append(E("Fish", 496, 326, 14, 14, "#222222"))
        for bx, by, bs in [(600,220,16),(630,180,12),(655,140,10),(610,255,10)]:
            p.append(E("Bubbles", bx, by, bs, bs, "#cfeeff"))
        return p
    if kind == "owl":
        p.append(L("Branch", [(180,505),(620,485)], "#6d4c2f", 18))
        p.append(E("Leaves", 150, 470, 90, 45, "#2f7d32"))
        p.append(E("Leaves", 560, 455, 90, 45, "#388e3c"))
        p.append(E("Owl", 305, 240, 195, 270, s["body"]))
        p.append(E("Owl", 335, 360, 135, 115, "#e8dcc3"))
        p.append(P("Owl", [(330,260),(360,205),(390,258)], s["accent"]))
        p.append(P("Owl", [(415,258),(445,205),(475,260)], s["accent"]))
        p.append(E("Owl", 340, 275, 58, 58, "#ffffff"))
        p.append(E("Owl", 410, 275, 58, 58, "#ffffff"))
        p.append(E("Owl", 355, 292, 28, 28, "#222222"))
        p.append(E("Owl", 425, 292, 28, 28, "#222222"))
        p.append(P("Owl", [(392,335),(412,335),(402,358)], "#f2994a"))
        p.append(E("Owl", 300, 330, 42, 130, s["accent"]))
        p.append(E("Owl", 463, 330, 42, 130, s["accent"]))
        for fx, fy in [(365,395),(395,405),(430,395)]:
            p.append(E("Owl", fx, fy, 12, 12, "#8a6d4b"))
        p.append(L("Owl", [(375,500),(370,522)], "#f2994a", 5))
        p.append(L("Owl", [(430,498),(435,520)], "#f2994a", 5))
        return p
    if kind == "elephant":
        for i, hh in enumerate([150, 200, 170, 220, 185, 210]):
            bx = 40 + i * 135
            p.append(P("FarPines", [(bx-38,430),(bx+38,430),(bx,430-hh)], "#2f6b4f" if i % 2 else "#35795a"))
        p += tree_prims(95, 520, 0.85, "#2f7d46")
        p += tree_prims(705, 525, 0.8, "#357a42")
        p.append(L("Tail", [(233,283),(203,337),(199,390)], "#7c828c", 17))
        p.append(E("Tail", 188, 392, 20, 31, "#4a4f57"))
        p.append(R("Legs", 277, 393, 43, 133, "#7c828c"))
        p.append(R("Legs", 485, 393, 43, 133, "#7c828c"))
        p.append(E("Legs", 265, 517, 68, 27, "#767c86"))
        p.append(E("Legs", 475, 517, 68, 27, "#767c86"))
        for tx in (490, 508, 526):
            p.append(E("Legs", tx, 529, 13, 10, "#e8e2d4"))
        p.append(E("Body", 220, 227, 363, 210, s["body"]))
        p.append(E("Body", 280, 330, 240, 100, s.get("belly", "#979da6")))
        p.append(E("Head", 527, 180, 200, 187, s["body"]))
        p.append(E("Ear", 541, 215, 75, 128, "#767c86"))
        p.append(E("Ear", 559, 235, 41, 88, "#868d97"))
        p.append(L("Trunk", [(683,277),(728,327),(725,407),(695,460)], s["body"], 40))
        p.append(L("Trunk", [(695,460),(681,495)], s["body"], 24))
        p.append(E("Trunk", 668, 492, 21, 19, s["body"]))
        p.append(E("Trunk", 687, 496, 19, 16, s["body"]))
        p.append(P("Tusks", [(659,341),(675,345),(688,395),(672,399)], "#efe7d6"))
        p.append(P("Tusks", [(679,350),(695,355),(709,419),(695,427),(681,383)], "#f7f3e8"))
        p.append(E("Eye", 625, 245, 21, 25, "#222222"))
        p.append(E("Eye", 631, 249, 7, 7, "#ffffff"))
        return p
    body_c, belly_c, ear_c, accent = s["body"], s.get("belly", s["body"]), s.get("ear", s["body"]), s.get("accent", s["body"])
    if kind in ("bird", "duck"):
        p.append(P("Tail", [(300,345),(195,295),(210,395)], accent))
        p.append(L("Legs", [(380,470),(375,540)], "#8a5a2b", 6))
        p.append(L("Legs", [(455,470),(460,540)], "#8a5a2b", 6))
        p.append(E("Body", 290, 310, 270, 185, body_c))
        p.append(E("Wing", 340, 350, 150, 95, accent))
        p.append(E("Head", 495, 215, 150, 140, body_c))
        if kind == "duck":
            p.append(E("Beak", 628, 295, 98, 42, "#f2994a"))
        else:
            p.append(P("Beak", [(638, 292), (700, 315), (638, 338)], "#f2994a"))
        p.append(E("Eye", 580, 265, 24, 24, "#222222"))
        p.append(E("Eye", 588, 271, 8, 8, "#ffffff"))
        if s.get("crest"):
            p.append(P("Crest", [(540,225),(565,180),(585,228)], accent))
        return p
    tail = s.get("tail", "curve")
    if tail == "curve":
        p.append(L("Tail", [(300,390),(215,300),(185,225)], body_c, 30))
    elif tail == "triangle":
        p.append(P("Tail", [(305,360),(205,285),(215,415)], body_c))
    elif tail == "bushy":
        p.append(E("Tail", 150, 300, 190, 110, body_c))
        p.append(E("Tail", 150, 315, 80, 80, "#ffffff"))
    for lx in (330, 545):
        p.append(R("Legs", lx, 470, 36, 115, s.get("leg", body_c)))
        p.append(E("Legs", lx-8, 572, 56, 20, s.get("leg", body_c)))
    p.append(E("Body", 230, 300, 350, 185, body_c))
    if belly_c != body_c:
        p.append(E("Body", 300, 385, 230, 95, belly_c))
    if s.get("stripes"):
        for sx in (320, 380, 440):
            p.append(R("Stripes", sx, 305, 17, 95, accent))
    if s.get("patch"):
        p.append(E("Patch", 280, 320, 92, 72, accent))
    p.append(E("Head", 520, 235, 185, 175, s.get("head", body_c)))
    ear = s.get("ear_type", "floppy")
    if ear == "floppy":
        p.append(E("Ear", 538, 205, 58, 125, ear_c))
    elif ear == "pointy":
        p.append(P("Ear", [(548,258),(575,185),(612,255)], ear_c))
        p.append(P("Ear", [(628,252),(665,190),(698,258)], ear_c))
        p.append(P("EarInner", [(562,248),(576,210),(596,248)], "#f4a9c0"))
        p.append(P("EarInner", [(643,242),(662,212),(682,246)], "#f4a9c0"))
    elif ear == "round":
        p.append(E("Ear", 535, 215, 52, 52, ear_c))
        p.append(E("Ear", 640, 215, 52, 52, ear_c))
        p.append(E("EarInner", 549, 229, 26, 26, "#f4a9c0"))
        p.append(E("EarInner", 654, 229, 26, 26, "#f4a9c0"))
    elif ear == "long":
        p.append(E("Ear", 532, 120, 40, 165, ear_c))
        p.append(E("Ear", 605, 120, 40, 165, ear_c))
        p.append(E("EarInner", 544, 140, 17, 120, "#f4a9c0"))
        p.append(E("EarInner", 617, 140, 17, 120, "#f4a9c0"))
    if s.get("eyepatch"):
        p.append(E("EyePatch", 588, 282, 58, 66, "#222222"))
    if s.get("snout", True):
        p.append(E("Snout", 650, 330, 115, 75, s.get("snout_c", "#f0d9ac")))
    if s.get("tongue"):
        p.append(E("Tongue", 712, 395, 30, 52, "#e77a8c"))
    p.append(E("Nose", 735, 342, 34, 25, "#333333"))
    p.append(E("Eye", 600, 298, 26, 32, "#222222"))
    p.append(E("Eye", 608, 306, 9, 10, "#ffffff"))
    if s.get("collar"):
        p.append(L("Collar", [(548,388),(612,452)], "#d43d2f", 16))
    return p

def b_house(s):
    p = [G("Sky", 0, 0, W, 410, s["sky0"], s["sky1"]),
         E("Sun", s.get("sun_x", 110), 70, 85, 85, s.get("sun_c", "#ffd94d"))]
    p += cloud_prims(spots=((520,70,170,44),(330,130,140,38)))
    p.append(E("Hills", -120, 330, 420, 150, s.get("hills", "#8fc07a")))
    p.append(R("Ground", 0, 405, W, 195, s["ground"]))
    p.append(P("Path", [(372,415),(428,415),(472,600),(328,600)], s.get("path_c", "#cfc4ae")))
    if s.get("fence"):
        for fx0, fx1 in [(15, 225), (575, 785)]:
            p.append(R("Fence", fx0, 392, fx1-fx0, 7, "#f5efdd"))
            p.append(R("Fence", fx0, 420, fx1-fx0, 7, "#f5efdd"))
            x = fx0 + 6
            while x < fx1 - 8:
                p.append(R("Fence", x, 378, 10, 58, "#f9f4e3"))
                x += 34
    if s.get("tree_side") == "left":
        p += tree_prims(105, 450, 0.8, s.get("tree_c", "#2f7d32"))
    elif s.get("tree_side") == "right":
        p += tree_prims(695, 455, 0.85, s.get("tree_c", "#2f7d32"))
    p.append(P("House", [(545,250),(625,285),(625,445),(545,410)], s["wall_dark"]))
    p.append(R("House", 260, 250, 285, 165, s["wall"]))
    p.append(R("House", 260, 392, 285, 23, s.get("found", "#a99c84")))
    p.append(P("House", [(545,392),(625,432),(625,445),(545,410)], s.get("found_dark", "#978a70")))
    p.append(P("Roof", [(400,168),(545,250),(650,298),(470,218)], s["roof_dark"]))
    p.append(P("Roof", [(235,262),(400,168),(400,262)], s["roof"]))
    p.append(P("Roof", [(400,168),(565,262),(400,262)], s["roof_mid"]))
    p.append(R("House", 478, 128, 30, 105, "#9c5a4a"))
    p.append(R("House", 470, 118, 46, 12, "#666666"))
    p.append(R("Door", 378, 322, 48, 93, "#fdfaf2"))
    p.append(R("Door", 384, 330, 36, 85, s.get("door_c", "#7a4a21")))
    p.append(E("Door", 408, 372, 11, 11, "#f2c14e"))
    for wx in (292, 452):
        p.append(R("Windows", wx, 278, 58, 62, "#ffffff"))
        p.append(R("Windows", wx+6, 284, 46, 50, s.get("window_c", "#a8d4f0")))
        p.append(R("Windows", wx+26, 282, 6, 54, "#ffffff"))
        p.append(R("Windows", wx+4, 306, 50, 6, "#ffffff"))
    p.append(P("Windows", [(562,300),(612,320),(612,385),(562,365)], "#ffffff"))
    p.append(P("Windows", [(568,308),(606,324),(606,378),(568,360)], s.get("window_c", "#a8d4f0")))
    for bx in (268, 352, 548):
        p.append(E("Bushes", bx, 388, 78, 42, "#2e7d32"))
        p.append(E("Bushes", bx+12, 378, 54, 34, "#43a047"))
    rng = random.Random(s.get("seed", 7))
    for c in ("#ef5350", "#ffd94d", "#ffffff", "#ff9ecb"):
        for _ in range(6):
            p.append(E("Flowers", rng.uniform(30, 760), rng.uniform(460, 580), 12, 12, c))
    return p

def b_object(s):
    obj = s["object"]
    if obj == "rocket":
        rng = random.Random(11)
        p = [G("Space", 0, 0, W, H, "#141b3d", "#2c3e63")]
        for _ in range(80):
            p.append(E("Stars", rng.uniform(0,790), rng.uniform(0,590), 4, 4, "#ffffff"))
        p.append(E("Planet", 560, 390, 190, 190, "#c97b4a"))
        p.append(E("Planet", 600, 440, 34, 20, "#a85f36"))
        p.append(E("Planet", 660, 490, 26, 16, "#a85f36"))
        p.append(E("Rocket", 345, 150, 110, 280, "#f2f2f2"))
        p.append(P("Rocket", [(345,170),(400,80),(455,170)], "#d43d2f"))
        p.append(E("Rocket", 368, 235, 64, 64, "#7fb6d9"))
        p.append(E("Rocket", 382, 248, 36, 36, "#bfe6ff"))
        p.append(P("Rocket", [(350,360),(300,470),(360,440)], "#d43d2f"))
        p.append(P("Rocket", [(450,360),(500,470),(440,440)], "#d43d2f"))
        p.append(E("Flame", 372, 425, 56, 95, "#f2994a"))
        p.append(E("Flame", 384, 450, 32, 60, "#ffd94d"))
        for cx in (250, 330, 420, 500):
            p.append(E("Smoke", cx, 545, 90, 42, "#aab4c4"))
        return p
    if obj == "flower":
        p = [G("Sky", 0, 0, W, 430, "#7ec8f7", "#d9f4ff"),
             E("Sun", 650, 60, 95, 95, "#ffd94d"),
             R("Ground", 0, 430, W, 170, "#58a85e"),
             L("Stem", [(400,600),(400,280)], "#2e7d32", 10),
             E("Leaves", 320, 430, 95, 38, "#43a047"), E("Leaves", 400, 490, 95, 38, "#388e3c")]
        for k in range(8):
            a = k * math.pi / 4
            p.append(E("Petals", 400+math.cos(a)*105-38, 230+math.sin(a)*105-38, 76, 76, s.get("petal", "#ff6b9d")))
        p.append(E("Center", 355, 185, 90, 90, "#ffd94d"))
        p.append(E("Center", 385, 215, 16, 16, "#222222"))
        p.append(E("Center", 425, 215, 16, 16, "#222222"))
        return p
    if obj == "tree":
        p = [G("Sky", 0, 0, W, 380, "#8fd0f5", "#e6f7ff"),
             E("Sun", 660, 60, 100, 100, "#ffd94d"),
             R("Ground", 0, 380, W, 220, "#5da85f"),
             E("Hill", -120, 330, 480, 150, "#7fb069")]
        p += tree_prims(400, 540, 1.25, "#2f7d32", apples=[(-90,-300),(20,-340),(110,-260),(-30,-220)])
        p += birds_prims(spots=((150,140),(220,110)))
        return p
    raise ValueError(f"object {obj!r} not in slim trio generator")

def b_abstract(s):
    rng = random.Random(s["seed"])
    pal = s["palette"]
    p = [R("Background", 0, 0, W, H, s.get("bg", "#101828"))]
    for i in range(16):
        c = pal[i % len(pal)]
        x, y = rng.uniform(-40, 760), rng.uniform(-30, 560)
        kind = rng.choice(["ellipse", "rect", "poly", "line"])
        layer = f"Shapes{i}"
        if kind == "ellipse":
            p.append(E(layer, x, y, rng.uniform(50, 230), rng.uniform(40, 190), c))
        elif kind == "rect":
            p.append(R(layer, x, y, rng.uniform(40, 220), rng.uniform(30, 170), c))
        elif kind == "poly":
            p.append(P(layer, [(x, y+rng.uniform(40,120)), (x+rng.uniform(50,160), y+rng.uniform(60,150)), (x+rng.uniform(20,120), y)], c))
        else:
            p.append(L(layer, [(x, y), (x+rng.uniform(-160, 220), y+rng.uniform(-120, 160))], c, rng.uniform(5, 18)))
    cx, cy = s.get("focal", (400, 300))
    p.append(E("Focal", cx-95, cy-95, 190, 190, pal[0]))
    p.append(E("Focal", cx-48, cy-48, 96, 96, pal[-1]))
    return p

BUILDERS = {"landscape": b_landscape, "animal": b_animal, "house": b_house, "abstract": b_abstract, "object": b_object}

SPECS = [
 {"slug":"dawn-mountains","prompt":"Sunrise over purple mountains and a lake, golden sun low on the horizon","kind":"landscape","bg":"#7b4b94","sky0":"#3d3468","sky1":"#ffb56b","sun":(400,300,80,"#ffd27a"),"glow":"#ff9e7a","mountains":[(0,430),(150,300),(260,380),(420,270),(560,390),(700,310),(800,400)],"snow":True,"lake":("#e88ca0","#2c3e63"),"reflection":"#ffd27a","cloud_c":"#f7c8dd","clouds":True},
 {"slug":"dog","prompt":"A golden-brown dog with floppy ears, red collar and tongue out, standing on grass","kind":"animal","animal":"dog","bg":"#aee2ff","sky0":"#8fd3f7","sky1":"#d9f7ff","ground":"#5da85f","body":"#d99a4e","belly":"#c98a3f","ear":"#8a5a2b","snout_c":"#f0d9ac","tongue":True,"collar":True,"tail":"curve"},
 {"slug":"cream-house","prompt":"A cream house with a red roof, garden, fence and apple tree","kind":"house","bg":"#87bfe8","sky0":"#4aa3e8","sky1":"#d8f2ff","ground":"#5da85f","wall":"#f0dfbc","wall_dark":"#cbb287","roof":"#c75f38","roof_mid":"#a94d2b","roof_dark":"#8a3d24","tree_side":"left","fence":True,"seed":41},
 {"slug":"rocket-space","prompt":"A cartoon rocket launching into space past a planet and stars","kind":"object","object":"rocket","bg":"#141b3d"},
 {"slug":"flower-garden","prompt":"A big pink flower with a smiling centre in a sunny garden","kind":"object","object":"flower","bg":"#7ec8f7","petal":"#ff6b9d"},
 {"slug":"lone-tree","prompt":"A lone apple tree in a sunny meadow with birds in the sky","kind":"object","object":"tree","bg":"#8fd0f5"},
]

def prims_for(spec):
    return BUILDERS[spec["kind"]](spec)

GIMP_HELPERS = """
def _fg(c):
    Gimp.context_set_foreground(Gegl.Color.new(c))
    Gimp.context_set_opacity(100.0)
    Gimp.context_set_brush_size(3.0)
_layers = {}
def _layer(name):
    if name not in _layers:
        layer = Gimp.Layer.new(img, name, img.get_width(), img.get_height(), Gimp.ImageType.RGBA_IMAGE, 100.0, Gimp.LayerMode.NORMAL)
        img.insert_layer(layer, None, 0)
        _layers[name] = layer
    return _layers[name]
def _rect(layer, x, y, w, h, c):
    _fg(c)
    for yy in range(int(round(y)), int(round(y + h))):
        Gimp.paintbrush_default(layer, [float(x), yy + 0.5, float(x + w), yy + 0.5])
def _ell(layer, x, y, w, h, c):
    _fg(c)
    for row in range(int(round(h))):
        dy = (row + 0.5) / h * 2.0 - 1.0
        half = math.sqrt(max(0.0, 1.0 - dy * dy)) * w / 2.0
        Gimp.paintbrush_default(layer, [x + w / 2.0 - half, y + row + 0.5, x + w / 2.0 + half, y + row + 0.5])
def _poly(layer, pts, c):
    _fg(c)
    ymin = int(math.ceil(min(p[1] for p in pts)))
    ymax = int(math.floor(max(p[1] for p in pts)))
    n = len(pts)
    for yy in range(ymin, ymax):
        yc = yy + 0.5
        xs = []
        for i in range(n):
            x1, y1 = pts[i]
            x2, y2 = pts[(i + 1) % n]
            if (y1 <= yc < y2) or (y2 <= yc < y1):
                xs.append(x1 + (yc - y1) * (x2 - x1) / (y2 - y1))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            Gimp.paintbrush_default(layer, [xs[i], yc, xs[i + 1], yc])
def _line(layer, pts, c, size):
    _fg(c)
    Gimp.context_set_brush_size(float(size))
    Gimp.paintbrush_default(layer, [float(v) for p in pts for v in p])
def _grad(layer, x, y, w, h, c0, c1):
    a = tuple(int(c0[i:i+2], 16) for i in (1, 3, 5))
    b = tuple(int(c1[i:i+2], 16) for i in (1, 3, 5))
    for yy in range(int(round(y)), int(round(y + h))):
        t = (yy - y) / max(1.0, h - 1)
        col = "#%02x%02x%02x" % tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))
        _fg(col)
        Gimp.context_set_brush_size(4.0)
        Gimp.paintbrush_default(layer, [float(x), yy + 0.5, float(x + w), yy + 0.5])
"""

def gimp_code(img_id, prims):
    lines = [f"img = get_image({img_id})", "img.undo_disable()"]
    lines.append(GIMP_HELPERS)
    counters = {}
    for layer, op, args, color, size in prims:
        var = f"L{len(counters)}" if layer not in counters else counters[layer]
        if layer not in counters:
            counters[layer] = var
            lines.append(f"{var} = _layer({layer!r})")
        if op == "rect":
            x, y, w, h = args
            lines.append(f"_rect({var}, {x!r}, {y!r}, {w!r}, {h!r}, {color!r})")
        elif op == "ellipse":
            x, y, w, h = args
            lines.append(f"_ell({var}, {x!r}, {y!r}, {w!r}, {h!r}, {color!r})")
        elif op == "poly":
            lines.append(f"_poly({var}, {args!r}, {color!r})")
        elif op == "line":
            lines.append(f"_line({var}, {args!r}, {color!r}, {size!r})")
        elif op == "grad":
            x, y, w, h = args
            lines.append(f"_grad({var}, {x!r}, {y!r}, {w!r}, {h!r}, {color[0]!r}, {color[1]!r})")
    lines.append("img.undo_enable()")
    lines.append("result = 'ok'")
    return "\n".join(lines)

KRITA_HELPERS = """
def _lerp_hex(c0, c1, t):
    a = tuple(int(c0[i:i+2], 16) for i in (1, 3, 5))
    b = tuple(int(c1[i:i+2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))
"""

def krita_code(slug, prims):
    lines = [f"doc = Krita.instance().createDocument({W}, {H}, {slug!r}, \"RGBA\", \"U8\", \"sRGB built-in\", 72.0)",
             "if doc is None: raise RuntimeError('createDocument returned None')",
             "show_document(doc)"]
    lines.append(KRITA_HELPERS)
    counters = {}
    prev = None
    for layer, op, args, color, size in prims:
        if layer not in counters:
            var = f"N{len(counters)}"
            counters[layer] = var
            if prev is None:
                lines.append(f"_tops = doc.topLevelNodes()")
                lines.append(f"{var} = _tops[0] if _tops else doc.createNode({layer!r}, 'paintlayer')")
                lines.append(f"if not _tops: doc.rootNode().addChildNode({var}, None)")
            else:
                lines.append(f"{var} = doc.createNode({layer!r}, 'paintlayer')")
                lines.append(f"doc.rootNode().addChildNode({var}, {prev})")
            lines.append(f"{var}.setName({layer!r})")
            lines.append(f"try: doc.setActiveNode({var})")
            lines.append("except Exception: pass")
            prev = var
        var = counters[layer]
        if op == "rect":
            x, y, w, h = args
            lines.append(f"fill_rect(doc, {var}, {x!r}, {y!r}, {w!r}, {h!r}, {color!r})")
        elif op == "ellipse":
            x, y, w, h = args
            lines.append(f"fill_ellipse(doc, {var}, {x!r}, {y!r}, {w!r}, {h!r}, {color!r})")
        elif op == "poly":
            lines.append(f"fill_polygon(doc, {var}, {args!r}, {color!r})")
        elif op == "line":
            lines.append(f"paint_polyline(doc, {var}, {args!r}, {color!r}, {size!r})")
        elif op == "grad":
            x, y, w, h = args
            lines.append(f"for _yy in range({int(y)}, {int(y+h)}, 16):")
            lines.append(f"    fill_rect(doc, {var}, {x!r}, _yy, {w!r}, min(16, {int(y+h)} - _yy), _lerp_hex({color[0]!r}, {color[1]!r}, (_yy - {int(y)}) / max(1, {int(h)} - 1)))")
    lines.append("result = {'document': doc.name()}")
    return "\n".join(lines)


# ---------- prompt -> spec (keyword driven, for the web app) ----------

_ANIMAL_PRESETS = {
    "dog": {"body": "#d99a4e", "belly": "#c98a3f", "ear": "#8a5a2b", "ear_type": "floppy",
            "snout_c": "#f0d9ac", "tongue": True, "collar": True, "tail": "curve"},
    "cat": {"body": "#e8913a", "belly": "#f2b26b", "ear": "#e8913a", "accent": "#b55a1e",
            "ear_type": "pointy", "snout_c": "#f7d9b0", "stripes": True, "tail": "curve"},
    "fox": {"body": "#d95f2b", "belly": "#f7ead0", "ear": "#d95f2b", "accent": "#333333",
            "ear_type": "pointy", "snout_c": "#ffffff", "tail": "bushy", "leg": "#8a4a2b"},
    "bear": {"body": "#8a5a33", "belly": "#6d4525", "ear": "#8a5a33", "ear_type": "round",
             "snout_c": "#d9b382", "tail": "none"},
    "panda": {"body": "#f4f4f4", "head": "#f4f4f4", "ear": "#222222", "ear_type": "round",
              "snout_c": "#ffffff", "eyepatch": True, "leg": "#222222", "tail": "none"},
    "rabbit": {"body": "#b8b0a8", "belly": "#d8d2cc", "ear": "#b8b0a8", "ear_type": "long",
               "snout_c": "#e8e0d8", "tail": "curve"},
    "bird": {"body": "#4a90d9", "accent": "#2f6fb2", "crest": True, "tail": "triangle"},
    "duck": {"body": "#ffd94d", "accent": "#f2b84b"},
    "fish": {"body": "#f2994a", "accent": "#d96c2c"},
    "goldfish": {"body": "#f2994a", "accent": "#d96c2c"},
    "owl": {"body": "#8a6242", "accent": "#5d4230"},
    "elephant": {"body": "#8a8f98", "belly": "#979da6", "ear": "#767c86", "accent": "#6f757f"},
}


def spec_from_prompt(prompt):
    """Map a free-text prompt to a parametric scene spec for the builders."""
    p = (prompt or "").lower()
    night = any(w in p for w in ("night", "starry", "midnight", "dark sky"))
    sunset = any(w in p for w in ("sunset", "dawn", "sunrise", "dusk", "evening", "golden hour"))
    winter = any(w in p for w in ("winter", "snow", "snowy"))
    autumn = any(w in p for w in ("autumn", "fall ", "orange leaves"))
    if night:
        sky = {"sky0": "#101736", "sky1": "#3d3468", "sun_c": "#f4f1de", "sun": (620, 105, 62, "#f4f1de"),
               "glow": "#8fa3c8", "ground": "#2c3e2f", "stars": True, "window_c": "#ffd94d"}
    elif sunset:
        sky = {"sky0": "#3d3468", "sky1": "#ffb56b", "sun_c": "#ffd27a", "sun": (400, 300, 80, "#ffd27a"),
               "glow": "#ff9e7a", "ground": "#55a05a", "window_c": "#ffd94d"}
    elif winter:
        sky = {"sky0": "#7d9cc4", "sky1": "#e8f2ff", "sun_c": "#f4f6ff", "sun": (400, 110, 70, "#f4f6ff"),
               "glow": "#ffffff", "ground": "#f4f8ff", "window_c": "#a8d4f0"}
    elif autumn:
        sky = {"sky0": "#7fb6d9", "sky1": "#ffe3b3", "sun_c": "#ffd94d", "sun": (120, 90, 75, "#ffd94d"),
               "glow": "#fff3b0", "ground": "#c9853f", "window_c": "#a8d4f0"}
    else:
        sky = {"sky0": "#4aa3e8", "sky1": "#d8f2ff", "sun_c": "#ffd94d", "sun": (660, 85, 75, "#ffd94d"),
               "glow": "#fff3b0", "ground": "#5da85f", "window_c": "#a8d4f0"}
    seed = abs(hash(p)) % 10000

    for animal, preset in _ANIMAL_PRESETS.items():
        if animal in p:
            spec = {"slug": "app-animal", "prompt": prompt, "kind": "animal", "animal": animal,
                    "bg": sky["sky0"], **sky, **preset}
            if animal in ("fish", "goldfish"):
                spec["animal"] = "fish"
                spec["sky0"], spec["sky1"], spec["ground"] = "#2b8fd8", "#1d6fa8", "#14507e"
            return spec

    if any(w in p for w in ("house", "home", "cottage", "villa", "hut")):
        wall_c = "#f0dfbc"
        for word, col in (("blue", "#7fb6d9"), ("red", "#c95f4a"), ("pink", "#f2a9bc"),
                          ("yellow", "#f2d06b"), ("green", "#8fc48a"), ("white", "#f2f0e8"),
                          ("orange", "#f2994a"), ("purple", "#b8a9d9"), ("lavender", "#b8a9d9")):
            if word in p:
                wall_c = col
                break
        return {"slug": "app-house", "prompt": prompt, "kind": "house", "bg": sky["sky0"], **sky,
                "wall": wall_c, "wall_dark": "#cbb287",
                "roof": "#c75f38", "roof_mid": "#a94d2b", "roof_dark": "#8a3d24",
                "tree_side": "right" if "right" in p else "left",
                "tree_c": "#d96c2c" if autumn else "#2f7d32",
                "fence": "fence" not in p or True, "seed": seed, "sun_x": sky["sun"][0]}

    if "rocket" in p or "space" in p:
        return {"slug": "app-rocket", "prompt": prompt, "kind": "object", "object": "rocket", "bg": "#141b3d"}
    if "flower" in p:
        petal = "#ff6b9d"
        for word, col in (("red", "#e0455a"), ("white", "#f7f3e8"), ("yellow", "#ffd94d"), ("purple", "#b388e8")):
            if word in p:
                petal = col
                break
        return {"slug": "app-flower", "prompt": prompt, "kind": "object", "object": "flower",
                "bg": sky["sky0"], "petal": petal}
    if "tree" in p and "mountain" not in p and "forest" not in p:
        return {"slug": "app-tree", "prompt": prompt, "kind": "object", "object": "tree", "bg": sky["sky0"]}

    if any(w in p for w in ("abstract", "pattern", "geometric", "shapes")):
        return {"slug": "app-abstract", "prompt": prompt, "kind": "abstract", "bg": "#101828",
                "palette": ["#ff6b6b", "#f7d774", "#4ecdc4", "#ff9f68"], "seed": seed, "focal": (400, 300)}

    # default: landscape
    spec = {"slug": "app-landscape", "prompt": prompt, "kind": "landscape", "bg": sky["sky0"], **sky, "seed": seed}
    if "island" in p or "beach" in p or "sea" in p or "ocean" in p:
        spec.update({"island": "island" in p, "lake": ("#2b9fd8", "#1d6fa8") if "island" not in p else None,
                     "tree": (400, 535, 0.95) if "island" in p else None, "tree_c": "#2e8b47"})
        if "island" in p:
            spec.pop("lake", None)
    if "mountain" in p or "lake" in p or "valley" in p:
        spec["mountains"] = [(0,430),(150,300),(260,380),(420,270),(560,390),(700,310),(800,400)]
        spec["snow"] = winter or "snow" in p
        spec["mountain_c"] = "#aebfd4" if winter else "#7a86b8"
        if "lake" in p:
            spec["lake"] = ("#bcd2e8", "#6d8aa8") if winter else ("#e88ca0", "#2c3e63") if sunset else ("#6fb7d9", "#2b6fa8")
            spec["reflection"] = "#ffd27a"
    if "forest" in p or "pine" in p:
        spec["pines"] = [(120,520,260),(200,545,190),(640,530,230),(720,550,170)]
        spec["ground"] = "#4a7a5a"
    if "desert" in p or "dune" in p:
        spec["ground"] = "#e8b45a"
        spec["dunes"] = ("#f2cd7e", "#dc9f40")
        spec.pop("mountains", None)
    if "tree" in p:
        spec["tree"] = (230, 520, 1.0)
        spec["apples"] = "apple" in p
    if "rain" in p:
        spec["rain"] = True
    if "flower" in p or "meadow" in p or "garden" in p:
        spec["flowers"] = True
    return spec
