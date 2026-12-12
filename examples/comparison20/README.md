# Comparison 20: GIMP vs Krita vs Three.js vs Blender

Twenty prompts, each rendered at 800×600 in **all four** engines from one
shared parametric scene specification (per-prompt prims JSON in `prims/`):
GIMP (brush-stroke raster fills), Krita (pixel-data helpers), Three.js
(extruded shapes rendered headlessly in Node via headless-gl), and
Blender (extruded meshes rendered in Eevee). Same layout intent everywhere —
the differences are each engine's shading, edges, and speed.

Contact sheet: [gimp](gimp_contact_sheet.png) · 
Contact sheet: [krita](krita_contact_sheet.png) · 
Contact sheet: [threejs](threejs_contact_sheet.png) · 
Contact sheet: [blender](blender_contact_sheet.png) · 

## Images

| # | Prompt | GIMP | Krita | Three.js | Blender |
|---|---|---|---|---|---|
| 1 | Sunrise over purple mountains and a lake, golden sun low on the horizon | <img src="gimp/dawn-mountains.png" width="180"> | <img src="krita/dawn-mountains.png" width="180"> | <img src="threejs/dawn-mountains.png" width="180"> | <img src="blender/dawn-mountains.png" width="180"> |
| 2 | Bright midday meadow with a single apple tree, blue sky and white clouds | <img src="gimp/midday-meadow.png" width="180"> | <img src="krita/midday-meadow.png" width="180"> | <img src="threejs/midday-meadow.png" width="180"> | <img src="blender/midday-meadow.png" width="180"> |
| 3 | Orange sunset over the sea with the sun reflecting on water | <img src="gimp/sunset-sea.png" width="180"> | <img src="krita/sunset-sea.png" width="180"> | <img src="threejs/sunset-sea.png" width="180"> | <img src="blender/sunset-sea.png" width="180"> |
| 4 | Snowy valley with a lone tree and pale winter sun | <img src="gimp/winter-valley.png" width="180"> | <img src="krita/winter-valley.png" width="180"> | <img src="threejs/winter-valley.png" width="180"> | <img src="blender/winter-valley.png" width="180"> |
| 5 | Desert dunes under a hot midday sun, clear sky | <img src="gimp/desert-dunes.png" width="180"> | <img src="krita/desert-dunes.png" width="180"> | <img src="threejs/desert-dunes.png" width="180"> | <img src="blender/desert-dunes.png" width="180"> |
| 6 | A golden-brown dog with floppy ears, red collar and tongue out, standing on grass | <img src="gimp/dog.png" width="180"> | <img src="krita/dog.png" width="180"> | <img src="threejs/dog.png" width="180"> | <img src="blender/dog.png" width="180"> |
| 7 | An orange tabby cat with stripes, pointy ears and a curved tail sitting on grass | <img src="gimp/cat.png" width="180"> | <img src="krita/cat.png" width="180"> | <img src="threejs/cat.png" width="180"> | <img src="blender/cat.png" width="180"> |
| 8 | A red fox with a white chest, pointy ears and a bushy tail in a clearing | <img src="gimp/fox.png" width="180"> | <img src="krita/fox.png" width="180"> | <img src="threejs/fox.png" width="180"> | <img src="blender/fox.png" width="180"> |
| 9 | A panda with black ears, black eye patches and black limbs on green grass | <img src="gimp/panda.png" width="180"> | <img src="krita/panda.png" width="180"> | <img src="threejs/panda.png" width="180"> | <img src="blender/panda.png" width="180"> |
| 10 | A brown owl with big eyes and a small orange beak perched on a branch at dusk | <img src="gimp/owl.png" width="180"> | <img src="krita/owl.png" width="180"> | <img src="threejs/owl.png" width="180"> | <img src="blender/owl.png" width="180"> |
| 11 | A cream house with a red roof, garden, fence and apple tree | <img src="gimp/cream-house.png" width="180"> | <img src="krita/cream-house.png" width="180"> | <img src="threejs/cream-house.png" width="180"> | <img src="blender/cream-house.png" width="180"> |
| 12 | A blue house with a dark roof and a stone path | <img src="gimp/blue-house.png" width="180"> | <img src="krita/blue-house.png" width="180"> | <img src="threejs/blue-house.png" width="180"> | <img src="blender/blue-house.png" width="180"> |
| 13 | A red cottage with a brown roof among autumn trees | <img src="gimp/red-cottage.png" width="180"> | <img src="krita/red-cottage.png" width="180"> | <img src="threejs/red-cottage.png" width="180"> | <img src="blender/red-cottage.png" width="180"> |
| 14 | A lavender house at night with warm yellow windows | <img src="gimp/lavender-house-night.png" width="180"> | <img src="krita/lavender-house-night.png" width="180"> | <img src="threejs/lavender-house-night.png" width="180"> | <img src="blender/lavender-house-night.png" width="180"> |
| 15 | A cartoon rocket launching into space past a planet and stars | <img src="gimp/rocket-space.png" width="180"> | <img src="krita/rocket-space.png" width="180"> | <img src="threejs/rocket-space.png" width="180"> | <img src="blender/rocket-space.png" width="180"> |
| 16 | A big pink flower with a smiling centre in a sunny garden | <img src="gimp/flower-garden.png" width="180"> | <img src="krita/flower-garden.png" width="180"> | <img src="threejs/flower-garden.png" width="180"> | <img src="blender/flower-garden.png" width="180"> |
| 17 | A lone apple tree in a sunny meadow with birds in the sky | <img src="gimp/lone-tree.png" width="180"> | <img src="krita/lone-tree.png" width="180"> | <img src="threejs/lone-tree.png" width="180"> | <img src="blender/lone-tree.png" width="180"> |
| 18 | Abstract composition of coral circles and bars on deep navy | <img src="gimp/abstract-coral-navy.png" width="180"> | <img src="krita/abstract-coral-navy.png" width="180"> | <img src="threejs/abstract-coral-navy.png" width="180"> | <img src="blender/abstract-coral-navy.png" width="180"> |
| 19 | Soft pastel abstract shapes on white, pink mint and butter yellow | <img src="gimp/abstract-pastel.png" width="180"> | <img src="krita/abstract-pastel.png" width="180"> | <img src="threejs/abstract-pastel.png" width="180"> | <img src="blender/abstract-pastel.png" width="180"> |
| 20 | Pop-art abstract, bold primary colors on yellow | <img src="gimp/abstract-pop.png" width="180"> | <img src="krita/abstract-pop.png" width="180"> | <img src="threejs/abstract-pop.png" width="180"> | <img src="blender/abstract-pop.png" width="180"> |

## Timings (seconds, measured per step)

GIMP: create_canvas + paint_scene + save_image + close_image. Krita: create_and_paint (one exec) + save_image + close_image. Three.js: node process (build + render, headless-gl). Blender: launch overhead (process start) + scene_build + render_and_save. App autostart (first ping per app) excluded from per-image totals.

| # | Prompt | GIMP | Krita | Three.js | Blender |
|---|---|---|---|---|---|
| 1 | Sunrise over purple mountains and a lake, golden sun low on the horizon | 17.6s | 4.8s | 0.7s | 2.1s |
| 2 | Bright midday meadow with a single apple tree, blue sky and white clouds | 18.1s | 2.1s | 0.7s | 2.2s |
| 3 | Orange sunset over the sea with the sun reflecting on water | 16.0s | 4.4s | 0.6s | 1.9s |
| 4 | Snowy valley with a lone tree and pale winter sun | 20.0s | 5.0s | 0.6s | 1.9s |
| 5 | Desert dunes under a hot midday sun, clear sky | 17.6s | 3.5s | 0.6s | 1.8s |
| 6 | A golden-brown dog with floppy ears, red collar and tongue out, standing on grass | 16.7s | 3.5s | 0.6s | 1.9s |
| 7 | An orange tabby cat with stripes, pointy ears and a curved tail sitting on grass | 16.6s | 3.1s | 0.6s | 2.0s |
| 8 | A red fox with a white chest, pointy ears and a bushy tail in a clearing | 17.3s | 2.2s | 0.6s | 1.9s |
| 9 | A panda with black ears, black eye patches and black limbs on green grass | 16.3s | 15.0s | 0.6s | 1.9s |
| 10 | A brown owl with big eyes and a small orange beak perched on a branch at dusk | 15.3s | 3.3s | 0.6s | 5.7s |
| 11 | A cream house with a red roof, garden, fence and apple tree | 21.7s | 5.8s | 0.7s | 2.8s |
| 12 | A blue house with a dark roof and a stone path | 21.5s | 4.8s | 0.7s | 2.6s |
| 13 | A red cottage with a brown roof among autumn trees | 23.6s | 3.5s | 0.7s | 2.7s |
| 14 | A lavender house at night with warm yellow windows | 21.0s | 5.6s | 0.7s | 2.4s |
| 15 | A cartoon rocket launching into space past a planet and stars | 16.9s | 3.2s | 0.7s | 3.2s |
| 16 | A big pink flower with a smiling centre in a sunny garden | 15.8s | 5.4s | 0.6s | 2.0s |
| 17 | A lone apple tree in a sunny meadow with birds in the sky | 21.2s | 3.0s | 0.6s | 1.9s |
| 18 | Abstract composition of coral circles and bars on deep navy | 17.8s | 9.0s | 0.6s | 1.7s |
| 19 | Soft pastel abstract shapes on white, pink mint and butter yellow | 19.1s | 6.5s | 0.6s | 1.8s |
| 20 | Pop-art abstract, bold primary colors on yellow | 18.4s | 2.7s | 0.7s | 1.7s |
| **Average** | | **18.4s** | **4.8s** | **0.6s** | **2.3s** |
| **Fastest** | | 15.3s | 2.1s | 0.6s | 1.7s |

### Per-step breakdown

**dawn-mountains** — Sunrise over purple mountains and a lake, golden sun low on the horizon
- Gimp (17.6s): create canvas 0.1s + paint scene 17.0s + save image 0.4s + close image 0.0s
- Krita (4.8s): create and paint 4.3s + save image 0.0s + close image 0.4s
- Threejs (0.7s): build 0.0s + render 0.5s + node render total 0.7s (engine=gl)
- Blender (2.1s): launch overhead 0.7s + scene build 0.2s + render and save 1.2s

**midday-meadow** — Bright midday meadow with a single apple tree, blue sky and white clouds
- Gimp (18.1s): create canvas 0.0s + paint scene 17.7s + save image 0.3s + close image 0.0s
- Krita (2.1s): create and paint 2.0s + save image 0.1s + close image 0.0s
- Threejs (0.7s): build 0.0s + render 0.5s + node render total 0.7s (engine=gl)
- Blender (2.2s): launch overhead 0.7s + scene build 0.5s + render and save 1.1s

**sunset-sea** — Orange sunset over the sea with the sun reflecting on water
- Gimp (16.0s): create canvas 0.0s + paint scene 15.7s + save image 0.3s + close image 0.0s
- Krita (4.4s): create and paint 4.3s + save image 0.0s + close image 0.0s
- Threejs (0.6s): build 0.0s + render 0.5s + node render total 0.6s (engine=gl)
- Blender (1.9s): launch overhead 0.7s + scene build 0.2s + render and save 1.1s

**winter-valley** — Snowy valley with a lone tree and pale winter sun
- Gimp (20.0s): create canvas 0.0s + paint scene 19.6s + save image 0.3s + close image 0.0s
- Krita (5.0s): create and paint 5.0s + save image 0.0s + close image 0.0s
- Threejs (0.6s): build 0.0s + render 0.5s + node render total 0.6s (engine=gl)
- Blender (1.9s): launch overhead 0.7s + scene build 0.2s + render and save 1.0s

**desert-dunes** — Desert dunes under a hot midday sun, clear sky
- Gimp (17.6s): create canvas 0.0s + paint scene 17.3s + save image 0.3s + close image 0.0s
- Krita (3.5s): create and paint 3.4s + save image 0.1s + close image 0.0s
- Threejs (0.6s): build 0.0s + render 0.5s + node render total 0.6s (engine=gl)
- Blender (1.8s): launch overhead 0.7s + scene build 0.2s + render and save 1.0s

**dog** — A golden-brown dog with floppy ears, red collar and tongue out, standing on grass
- Gimp (16.7s): create canvas 0.0s + paint scene 16.4s + save image 0.3s + close image 0.0s
- Krita (3.5s): create and paint 3.5s + save image 0.0s + close image 0.0s
- Threejs (0.6s): build 0.0s + render 0.5s + node render total 0.6s (engine=gl)
- Blender (1.9s): launch overhead 0.7s + scene build 0.2s + render and save 1.0s

**cat** — An orange tabby cat with stripes, pointy ears and a curved tail sitting on grass
- Gimp (16.6s): create canvas 0.0s + paint scene 16.2s + save image 0.3s + close image 0.0s
- Krita (3.1s): create and paint 3.1s + save image 0.0s + close image 0.0s
- Threejs (0.6s): build 0.0s + render 0.5s + node render total 0.6s (engine=gl)
- Blender (2.0s): launch overhead 0.7s + scene build 0.2s + render and save 1.1s

**fox** — A red fox with a white chest, pointy ears and a bushy tail in a clearing
- Gimp (17.3s): create canvas 0.0s + paint scene 16.9s + save image 0.3s + close image 0.0s
- Krita (2.2s): create and paint 1.7s + save image 0.0s + close image 0.5s
- Threejs (0.6s): build 0.0s + render 0.5s + node render total 0.6s (engine=gl)
- Blender (1.9s): launch overhead 0.7s + scene build 0.2s + render and save 1.1s

**panda** — A panda with black ears, black eye patches and black limbs on green grass
- Gimp (16.3s): create canvas 0.0s + paint scene 16.0s + save image 0.3s + close image 0.0s
- Krita (15.0s): create and paint 14.9s + save image 0.0s + close image 0.1s
- Threejs (0.6s): build 0.0s + render 0.5s + node render total 0.6s (engine=gl)
- Blender (1.9s): launch overhead 0.7s + scene build 0.2s + render and save 1.0s

**owl** — A brown owl with big eyes and a small orange beak perched on a branch at dusk
- Gimp (15.3s): create canvas 0.0s + paint scene 15.0s + save image 0.3s + close image 0.0s
- Krita (3.3s): create and paint 3.2s + save image 0.0s + close image 0.0s
- Threejs (0.6s): build 0.0s + render 0.4s + node render total 0.6s (engine=gl)
- Blender (5.7s): launch overhead 0.7s + scene build 0.2s + render and save 4.8s

**cream-house** — A cream house with a red roof, garden, fence and apple tree
- Gimp (21.7s): create canvas 0.0s + paint scene 21.3s + save image 0.4s + close image 0.0s
- Krita (5.8s): create and paint 5.7s + save image 0.0s + close image 0.0s
- Threejs (0.7s): build 0.0s + render 0.5s + node render total 0.7s (engine=gl)
- Blender (2.8s): launch overhead 0.7s + scene build 0.8s + render and save 1.2s

**blue-house** — A blue house with a dark roof and a stone path
- Gimp (21.5s): create canvas 0.0s + paint scene 21.1s + save image 0.3s + close image 0.0s
- Krita (4.8s): create and paint 4.7s + save image 0.1s + close image 0.0s
- Threejs (0.7s): build 0.0s + render 0.5s + node render total 0.7s (engine=gl)
- Blender (2.6s): launch overhead 0.7s + scene build 0.7s + render and save 1.2s

**red-cottage** — A red cottage with a brown roof among autumn trees
- Gimp (23.6s): create canvas 0.0s + paint scene 23.2s + save image 0.4s + close image 0.0s
- Krita (3.5s): create and paint 3.4s + save image 0.0s + close image 0.0s
- Threejs (0.7s): build 0.0s + render 0.5s + node render total 0.7s (engine=gl)
- Blender (2.7s): launch overhead 0.7s + scene build 0.8s + render and save 1.2s

**lavender-house-night** — A lavender house at night with warm yellow windows
- Gimp (21.0s): create canvas 0.0s + paint scene 20.6s + save image 0.3s + close image 0.0s
- Krita (5.6s): create and paint 5.5s + save image 0.0s + close image 0.0s
- Threejs (0.7s): build 0.0s + render 0.5s + node render total 0.7s (engine=gl)
- Blender (2.4s): launch overhead 0.7s + scene build 0.6s + render and save 1.1s

**rocket-space** — A cartoon rocket launching into space past a planet and stars
- Gimp (16.9s): create canvas 0.0s + paint scene 16.6s + save image 0.3s + close image 0.0s
- Krita (3.2s): create and paint 3.1s + save image 0.1s + close image 0.0s
- Threejs (0.7s): build 0.1s + render 0.5s + node render total 0.7s (engine=gl)
- Blender (3.2s): launch overhead 0.7s + scene build 1.3s + render and save 1.2s

**flower-garden** — A big pink flower with a smiling centre in a sunny garden
- Gimp (15.8s): create canvas 0.0s + paint scene 15.5s + save image 0.3s + close image 0.0s
- Krita (5.4s): create and paint 5.3s + save image 0.1s + close image 0.0s
- Threejs (0.6s): build 0.0s + render 0.5s + node render total 0.6s (engine=gl)
- Blender (2.0s): launch overhead 0.7s + scene build 0.2s + render and save 1.1s

**lone-tree** — A lone apple tree in a sunny meadow with birds in the sky
- Gimp (21.2s): create canvas 0.0s + paint scene 20.9s + save image 0.3s + close image 0.0s
- Krita (3.0s): create and paint 2.9s + save image 0.1s + close image 0.0s
- Threejs (0.6s): build 0.0s + render 0.5s + node render total 0.6s (engine=gl)
- Blender (1.9s): launch overhead 0.7s + scene build 0.2s + render and save 1.0s

**abstract-coral-navy** — Abstract composition of coral circles and bars on deep navy
- Gimp (17.8s): create canvas 0.0s + paint scene 17.4s + save image 0.3s + close image 0.0s
- Krita (9.0s): create and paint 8.9s + save image 0.1s + close image 0.0s
- Threejs (0.6s): build 0.0s + render 0.5s + node render total 0.6s (engine=gl)
- Blender (1.7s): launch overhead 0.7s + scene build 0.0s + render and save 1.0s

**abstract-pastel** — Soft pastel abstract shapes on white, pink mint and butter yellow
- Gimp (19.1s): create canvas 0.0s + paint scene 18.7s + save image 0.4s + close image 0.0s
- Krita (6.5s): create and paint 6.4s + save image 0.0s + close image 0.1s
- Threejs (0.6s): build 0.0s + render 0.4s + node render total 0.6s (engine=gl)
- Blender (1.8s): launch overhead 0.7s + scene build 0.1s + render and save 1.0s

**abstract-pop** — Pop-art abstract, bold primary colors on yellow
- Gimp (18.4s): create canvas 0.0s + paint scene 18.0s + save image 0.4s + close image 0.0s
- Krita (2.7s): create and paint 2.6s + save image 0.1s + close image 0.1s
- Threejs (0.7s): build 0.0s + render 0.5s + node render total 0.7s (engine=gl)
- Blender (1.7s): launch overhead 0.7s + scene build 0.1s + render and save 1.0s

## Observations

- **Speed averages:** Blender 2.3s, Three.js 0.6s, Krita 4.8s, GIMP 18.4s per image. GIMP is slowest because its scene exec issues thousands of individual paintbrush strokes; Three.js/Blender render whole scenes in ~1-3s once started.
- **GIMP vs Krita** look nearly identical (same prims through each app's raster helpers) — Krita's chalk/splatter dabs give slightly more texture on strokes.
- **Three.js** extrudes the same prims into a shallow diorama: flat colours with real-time shading/shadows, consistent with the 2D layout but with volume.
- **Blender** also extrudes the prims, with Eevee lighting/shadows giving the most dimensional result; per-image cost is dominated by process launch + render, not scene build.
- All four are fully programmatic and repeatable from the committed prims JSONs (`prims/<slug>.json`).
