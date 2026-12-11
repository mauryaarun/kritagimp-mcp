# Home with garden

![Home with garden](home_garden.png)

## Prompt

> build a home with garden in gimp as realistic

## How it was made

1600×1200 scene built in four layered passes via `run_gimp_python`
(custom scanline polygon/ellipse fills on full-canvas layers, undo
disabled during painting for speed):

1. **Sky**: per-row gradient (deep blue → pale horizon), sun with glow,
   layered clouds, bird strokes
2. **Landscape**: rolling hills, lawn with perspective mowing stripes,
   stone path with stepping stones, white picket fence
3. **House**: perspective side wall, two-tone shaded terracotta roof,
   brick chimney, framed windows with split-tone glass and curtains,
   plank door with brass knob, side window
4. **Garden**: two apple trees (branch + canopy blob clusters), bushes,
   soil beds with flower rows, scattered lawn flowers

A second texture pass added roof shingle rows, plaster grain on the
walls, grass-blade strokes, canopy speckle, window reflections, and
path cracks; a fix pass repaired shingle overshoot near the chimney.

## Notes

- Consistent light direction: sun from top-left, so left faces are lit
  and right faces shaded; soft contact shadows ground the house/trees.
- “Realistic” here means detailed shaded illustration — procedural
  painting can't reach photo realism without a photographic base image
  (AI generation was billing-blocked; see the dog example).
