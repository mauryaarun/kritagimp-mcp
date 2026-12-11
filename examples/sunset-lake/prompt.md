# Sunset lake

![Sunset lake](sunset_lake.png)

## Prompt

> create a sunset over a mountain lake in gimp

## How it was made

1600×1000 scene painted in a single layered `run_gimp_python` script
(undo disabled while painting):

- **Sky**: four-stop per-row gradient (indigo → purple → pink → amber),
  faint stars up top, sun with glow sitting on the horizon
- **Mountains**: two silhouette ranges (far range lighter for aerial
  perspective) with polygon snow caps; the near range occludes the sun
- **Lake**: vertical gradient (pink at the horizon → deep blue-purple),
  plus ~110 deterministic shimmer strokes widening toward the viewer to
  fake the sun's reflection
- **Shores**: dark headlands with stacked-triangle pine silhouettes, a
  rim-light stroke on each tree, bird silhouettes in the sky
- Sunset-tinted elongated clouds at reduced opacity

## Notes

- The cloud ellipses read a little geometric — softening them would
  take an airbrush/blur pass (`run_gimp_python` can apply Gegl filters).
- This is the cleanest demo of the gradient + polygon-scanline
  techniques: no per-element tool calls, just layered paint operations.
