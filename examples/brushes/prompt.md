# Brush strokes in GIMP and Krita

![GIMP brush strokes](gimp_brush_strokes.png)
![Krita brush strokes](krita_brush_strokes.png)

## Prompts

> paint a red diagonal stroke with the “2. Block 01” brush, and a blue
> diagonal with a bogus brush name (should fall back), in GIMP

> in Krita, paint a green chalk diagonal, a blue splatter diagonal,
> and a red flat horizontal line; list the brush presets and select one

## How they were made

- **GIMP** (`examples/brushes/gimp_brush_strokes.png`): `paint_strokes`
  with `brush_name="2. Block 01"` — GIMP's real brush engine (the
  result reports `brush_used`). A bogus brush name falls back to the
  current brush instead of failing. Hardness (0–1) and opacity are
  supported on every stroke.
- **Krita** (`examples/brushes/krita_brush_strokes.png`):
  `krita_paint_strokes` with simulated dab patterns — `chalk`
  (grainy, green diagonal), `splatter` (speckled, blue diagonal),
  `flat` (hard-edged, red horizontal), plus `round` (soft-edged) —
  blended by per-dab alpha in the bridge's pixel engine.
  `krita_list_brush_presets` enumerates Krita's 144 named paintop
  presets and `krita_set_brush_preset` selects one for interactive
  painting.

## Notes

- GIMP strokes use the installed GIMP brush resources by name; Krita
  pixel painting uses the bridge's dab patterns (deterministic), while
  named Krita presets apply to the interactive brush in the GUI.
