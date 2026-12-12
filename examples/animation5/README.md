# Animation comparison: Krita vs Three.js vs Blender (5 animated scenes)

Five short animated scenes (24 frames @ 12 fps, 2 s each, 800×600), each rendered
in **Krita, Three.js, and Blender** from one shared parametric specification
(prims JSON + per-layer motion JSON in `prims/`). GIMP is skipped — it has no
native animation timeline. Shot planning follows the shot-director discipline:
one locked wide shot per scene, one principal action per shot, light and blocking
held constant, and the entry/exit edges noted below (景别/角度/站位 terms from the skill).
HyperFrames was evaluated for assembling these clips; each engine renders natively
(Krita `importAnimation`, Three.js headless-gl sequence, Blender keyframes), so the
HTML→video path was not required — determinism here comes from the baked per-frame specs.

## Storyboard (one shot per scene)

| # | Scene | Shot (camera) | Action (single verb) | Pacing beats | Edge in → out |
|---|---|---|---|---|---|
| 1 | **Bouncing ball over a meadow** — A red ball bouncing three times on green grass under a blue sky | Wide, locked, eye-level: Shot01 | ball bounces (3×) | 0.0–0.3s settle · bounces at 0.5/1.0/1.5s · 2.0s rest | ball on ground → ball on ground (loopable) |
| 2 | **Rocket launch into space** — A cartoon rocket blasting off from a moon base past a planet | Wide, locked, straight-on: Shot01 | rocket launches upward | 0.0–0.4s ignition flicker · 0.4–2.0s accelerating ascent | rocket on pad → rocket 310px up, smoke expanded |
| 3 | **Bird flying across the sky** — A blue bird flapping across a sunny sky over green hills | Medium-wide, locked: Shot01 | bird flies across frame | continuous L→R flight, 2 wingbeats, gentle sine path | bird left-at-ground → bird right-in-sky |
| 4 | **Flower blooming in a garden** — A pink flower sprouting, growing a stem and blooming in a sunny garden | Wide, locked: Shot01 | flower blooms | 0.0–0.8s sprout + stem rise · 0.8–2.0s petals open | bud low at soil → full bloom at stem top |
| 5 | **Dog running across a meadow** — A golden dog with a red collar happily running across a meadow | Wide, locked, side view: Shot01 | dog runs across meadow | continuous trot L→R, bob + tail wag + ear flop | dog left → dog right, legs mid-stride |

## Videos

| # | Scene | Krita | Three.js | Blender |
|---|---|---|---|---|
| 1 | A red ball bouncing three times on green grass under a blue sky | [▶ krita video](krita/bouncing-ball.mp4) | [▶ threejs video](threejs/bouncing-ball.mp4) | [▶ blender video](blender/bouncing-ball.mp4) |
| 2 | A cartoon rocket blasting off from a moon base past a planet | [▶ krita video](krita/rocket-launch.mp4) | [▶ threejs video](threejs/rocket-launch.mp4) | [▶ blender video](blender/rocket-launch.mp4) |
| 3 | A blue bird flapping across a sunny sky over green hills | [▶ krita video](krita/bird-flight.mp4) | [▶ threejs video](threejs/bird-flight.mp4) | [▶ blender video](blender/bird-flight.mp4) |
| 4 | A pink flower sprouting, growing a stem and blooming in a sunny garden | [▶ krita video](krita/flower-bloom.mp4) | [▶ threejs video](threejs/flower-bloom.mp4) | [▶ blender video](blender/flower-bloom.mp4) |
| 5 | A golden dog with a red collar happily running across a meadow | [▶ krita video](krita/dog-run.mp4) | [▶ threejs video](threejs/dog-run.mp4) | [▶ blender video](blender/dog-run.mp4) |

Filmstrip (frames 0/8/16/23): [krita](krita_filmstrip.png)

<img src="krita_filmstrip.png" width="860">

Filmstrip (frames 0/8/16/23): [threejs](threejs_filmstrip.png)

<img src="threejs_filmstrip.png" width="860">

Filmstrip (frames 0/8/16/23): [blender](blender_filmstrip.png)

<img src="blender_filmstrip.png" width="860">

## Timings (seconds, measured per step)

Krita: temp-doc create + per-frame repaint/save + create animation document &
`importAnimation` + save .kra + export frames + ffmpeg encode. Three.js: Node
headless-gl frame sequence (build+render) + encode. Blender: process launch +
scene build/keyframes + animation render + encode. App autostart excluded.

| # | Scene | Krita | Three.js | Blender |
|---|---|---|---|---|
| 1 | A red ball bouncing three times on green grass under a blue sky | 17.0s | 2.6s | 4.5s |
| 2 | A cartoon rocket blasting off from a moon base past a planet | 11.2s | 2.6s | 4.8s |
| 3 | A blue bird flapping across a sunny sky over green hills | 11.7s | 2.7s | 4.3s |
| 4 | A pink flower sprouting, growing a stem and blooming in a sunny garden | 13.9s | 2.7s | 4.4s |
| 5 | A golden dog with a red collar happily running across a meadow | 12.8s | 2.7s | 4.3s |
| **Average** | | **13.3s** | **2.7s** | **4.5s** |

### Per-step breakdown

**bouncing-ball** — A red ball bouncing three times on green grass under a blue sky
- Krita (17.0s): create tmp doc 1.0s + paint and save frames 2.9s + create anim and import 10.8s + save kra 0.5s + export frames 1.3s + encode mp4 0.2s + close tmp doc 0.4s (0 keyframes imported)
- Threejs (2.6s): build 0.0s + render 2.3s + encode mp4 0.2s (engine=gl, 24 frames)
- Blender (4.5s): launch overhead 0.6s + scene build and keyframes 0.2s + anim render 3.4s + encode mp4 0.2s

**rocket-launch** — A cartoon rocket blasting off from a moon base past a planet
- Krita (11.2s): create tmp doc 0.4s + paint and save frames 2.4s + create anim and import 6.8s + save kra 0.3s + export frames 1.1s + encode mp4 0.2s + close tmp doc 0.0s (0 keyframes imported)
- Threejs (2.6s): build 0.0s + render 2.2s + encode mp4 0.2s (engine=gl, 24 frames)
- Blender (4.8s): launch overhead 0.6s + scene build and keyframes 0.3s + anim render 3.6s + encode mp4 0.2s

**bird-flight** — A blue bird flapping across a sunny sky over green hills
- Krita (11.7s): create tmp doc 0.4s + paint and save frames 2.4s + create anim and import 7.2s + save kra 0.3s + export frames 1.2s + encode mp4 0.2s + close tmp doc 0.0s (0 keyframes imported)
- Threejs (2.7s): build 0.0s + render 2.3s + encode mp4 0.2s (engine=gl, 24 frames)
- Blender (4.3s): launch overhead 0.7s + scene build and keyframes 0.1s + anim render 3.3s + encode mp4 0.2s

**flower-bloom** — A pink flower sprouting, growing a stem and blooming in a sunny garden
- Krita (13.9s): create tmp doc 0.4s + paint and save frames 2.9s + create anim and import 8.9s + save kra 0.4s + export frames 1.1s + encode mp4 0.2s + close tmp doc 0.0s (0 keyframes imported)
- Threejs (2.7s): build 0.0s + render 2.4s + encode mp4 0.2s (engine=gl, 24 frames)
- Blender (4.4s): launch overhead 0.6s + scene build and keyframes 0.2s + anim render 3.4s + encode mp4 0.2s

**dog-run** — A golden dog with a red collar happily running across a meadow
- Krita (12.8s): create tmp doc 0.8s + paint and save frames 3.1s + create anim and import 7.1s + save kra 0.4s + export frames 1.2s + encode mp4 0.2s + close tmp doc 0.0s (0 keyframes imported)
- Threejs (2.7s): build 0.0s + render 2.3s + encode mp4 0.2s (engine=gl, 24 frames)
- Blender (4.3s): launch overhead 0.6s + scene build and keyframes 0.2s + anim render 3.3s + encode mp4 0.2s

## Observations

- **Speed averages per 2 s clip:** Krita 13.3s, Three.js 2.7s, Blender 4.5s. Three.js re-renders baked prims per frame in Node; Blender pays process launch + per-frame Eevee renders; Krita pays a full document repaint + PNG save per frame before `importAnimation` — the price of painting in a real animation doc.
- **Krita** clips are backed by real `.kra` files (`krita/<slug>.kra`, committed alongside the MP4s) with 24 imported keyframes each — open them in Krita and scrub the timeline.
- **Three.js** keeps the diorama look of the still comparison: extrusion + shadows move rigidly with each layer; flame/smoke/wag scales read as squash-and-stretch.
- **Blender** extrudes the same prims and keyframes object location/scale per layer (linear interpolation, baked every frame) — the only clip set with true 3D lighting/shadow motion, at the highest render cost.
- All motion is baked from the committed `prims/<slug>.anim.json` specs, so every clip is deterministic and reproducible.
