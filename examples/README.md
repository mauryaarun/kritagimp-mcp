# Examples

Fresh example set (previous examples were cleared and replaced):

| Example | Prompt | Output |
|---|---|---|
| [Comparison 20: GIMP vs Krita vs Three.js vs Blender](comparison20/README.md) | 20 prompts rendered in **all four** engines, with per-step timings | <img src="comparison20/gimp_contact_sheet.png" width="220"> <img src="comparison20/krita_contact_sheet.png" width="220"> <img src="comparison20/threejs_contact_sheet.png" width="220"> <img src="comparison20/blender_contact_sheet.png" width="220"> |
| [Animation 5: Krita vs Three.js vs Blender](animation5/README.md) | 5 animated scenes (2s each) rendered in **all three animation engines** (GIMP skipped — no animation timeline), with filmstrips and per-step timings; Krita `.kra` files included | <img src="animation5/krita_filmstrip.png" width="220"> <img src="animation5/threejs_filmstrip.png" width="220"> <img src="animation5/blender_filmstrip.png" width="220"> |

Open the comparison READMEs for side-by-side images/videos and timing tables.
Per-scene specifications are committed as JSON in `comparison20/prims/` and
`animation5/prims/` (plus `*.anim.json` motion specs) so every output is
reproducible; generation drivers live in `animation5/tools/` and `app/`.
