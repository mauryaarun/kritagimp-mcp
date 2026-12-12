# Compare Trio: same prompts in GIMP, Krita, and Blender

Six prompts, each rendered at 800×600 in all three apps through the
KritaGIMP MCP Server (GIMP/Krita) or Blender's Python API (headless
Eevee render). GIMP and Krita share one parametric scene specification
translated into each app's painting primitives; Blender builds native
3D scenes from primitives, materials, lights, and a camera.

![Trio contact sheet](trio/trio_contact_sheet.png)

## Images

| # | Prompt | GIMP | Krita | Blender |
|---|---|---|---|---|
| 1 | A golden-brown dog with floppy ears, red collar and tongue out, standing on grass | <img src="trio/gimp/dog.png" width="220"> | <img src="trio/krita/dog.png" width="220"> | <img src="trio/blender/dog.png" width="220"> |
| 2 | A cream house with a red roof, garden, fence and apple tree | <img src="trio/gimp/cream-house.png" width="220"> | <img src="trio/krita/cream-house.png" width="220"> | <img src="trio/blender/cream-house.png" width="220"> |
| 3 | Sunrise over purple mountains and a lake, golden sun low on the horizon | <img src="trio/gimp/dawn-mountains.png" width="220"> | <img src="trio/krita/dawn-mountains.png" width="220"> | <img src="trio/blender/dawn-mountains.png" width="220"> |
| 4 | A cartoon rocket launching into space past a planet and stars | <img src="trio/gimp/rocket-space.png" width="220"> | <img src="trio/krita/rocket-space.png" width="220"> | <img src="trio/blender/rocket-space.png" width="220"> |
| 5 | A big pink flower with a smiling centre in a sunny garden | <img src="trio/gimp/flower-garden.png" width="220"> | <img src="trio/krita/flower-garden.png" width="220"> | <img src="trio/blender/flower-garden.png" width="220"> |
| 6 | A lone apple tree in a sunny meadow with birds in the sky | <img src="trio/gimp/lone-tree.png" width="220"> | <img src="trio/krita/lone-tree.png" width="220"> | <img src="trio/blender/lone-tree.png" width="220"> |

## Timings (seconds, measured per step)

GIMP steps: create_canvas + paint_scene + save_image + close_image.
Krita steps: create_and_paint (one exec) + save_image + close_image.
Blender steps: launch_and_script_overhead (process start + Blender startup) + scene_build + render_and_save; total is wall-clock per invocation.

| # | Prompt | GIMP total | Krita total | Blender total |
|---|---|---|---|---|
| 1 | A golden-brown dog with floppy ears, red collar and tongue out, standing on grass | 13.8s | 5.3s | 1.9s |
| 2 | A cream house with a red roof, garden, fence and apple tree | 18.9s | 1.9s | 2.0s |
| 3 | Sunrise over purple mountains and a lake, golden sun low on the horizon | 15.7s | 5.5s | 1.7s |
| 4 | A cartoon rocket launching into space past a planet and stars | 13.9s | 8.1s | 2.2s |
| 5 | A big pink flower with a smiling centre in a sunny garden | 12.8s | 1.5s | 2.0s |
| 6 | A lone apple tree in a sunny meadow with birds in the sky | 15.9s | 5.0s | 1.9s |
| **Average** | | **15.2s** | **4.5s** | **2.0s** |

### Per-step breakdown

**dog** — A golden-brown dog with floppy ears, red collar and tongue out, standing on grass
- GIMP (13.8s): create canvas 0.1s + paint scene 13.3s + save image 0.4s + close image 0.0s
- Krita (5.3s): create and paint 4.8s + save image 0.0s + close image 0.5s
- Blender (1.9s): launch and script overhead 0.7s + scene build 0.2s + render and save 1.1s

**cream-house** — A cream house with a red roof, garden, fence and apple tree
- GIMP (18.9s): create canvas 0.0s + paint scene 18.6s + save image 0.3s + close image 0.0s
- Krita (1.9s): create and paint 1.8s + save image 0.0s + close image 0.0s
- Blender (2.0s): launch and script overhead 0.6s + scene build 0.3s + render and save 1.0s

**dawn-mountains** — Sunrise over purple mountains and a lake, golden sun low on the horizon
- GIMP (15.7s): create canvas 0.0s + paint scene 15.4s + save image 0.3s + close image 0.0s
- Krita (5.5s): create and paint 5.5s + save image 0.0s + close image 0.0s
- Blender (1.7s): launch and script overhead 0.7s + scene build 0.0s + render and save 1.0s

**rocket-space** — A cartoon rocket launching into space past a planet and stars
- GIMP (13.9s): create canvas 0.0s + paint scene 13.6s + save image 0.3s + close image 0.0s
- Krita (8.1s): create and paint 8.0s + save image 0.1s + close image 0.0s
- Blender (2.2s): launch and script overhead 0.7s + scene build 0.5s + render and save 1.1s

**flower-garden** — A big pink flower with a smiling centre in a sunny garden
- GIMP (12.8s): create canvas 0.0s + paint scene 12.4s + save image 0.3s + close image 0.0s
- Krita (1.5s): create and paint 1.5s + save image 0.0s + close image 0.0s
- Blender (2.0s): launch and script overhead 0.7s + scene build 0.3s + render and save 1.1s

**lone-tree** — A lone apple tree in a sunny meadow with birds in the sky
- GIMP (15.9s): create canvas 0.0s + paint scene 15.6s + save image 0.3s + close image 0.0s
- Krita (5.0s): create and paint 4.9s + save image 0.1s + close image 0.0s
- Blender (1.9s): launch and script overhead 0.7s + scene build 0.2s + render and save 1.0s

## Observations

- **GIMP** paints the shared flat specifications faithfully with real brushes/fills; per-image cost is dominated by hundreds of paintbrush strokes in the scene exec.
- **Krita** renders the same specifications through its pixel-data helpers at comparable flat style; close/save reliability needed the setModified + projection-refresh fixes documented in the main README.
- **Blender** is the only true 3D renderer here: shaded volumes, perspective camera, and lights give depth the 2D apps fake with layered shapes — at the cost of a full process launch per image (see launch overhead) and scene-building being code, not strokes.
- All three pipelines are fully programmatic and repeatable: rerunning the generator skips existing outputs (delete a PNG to redo just that one).
