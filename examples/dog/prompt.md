# Dog

![Dog](dog.png)

## Prompt

> create an image of a dog using gimp

## How it was made

First an AI-generated dog photo was requested, but generation failed
(empty OpenCode balance), so the dog was drawn directly in GIMP with
layered shapes (`create_canvas`, `fill_rectangle`, `fill_ellipse`,
`draw_line`, `add_text_layer`):

- 1200×900 canvas: sky-blue background, green ground, sun and clouds
- Legs/paws first (so the body overlaps their tops), then tail as thick
  brush strokes, elliptical body/head, floppy ear, snout, tongue, nose,
  eye with highlight, red collar
- Grass tufts, flower dots, `Good Boy!` caption
- Exported with `save_image` to `dog.png`

## Notes

- Flat-illustration style: every element is a solid shape layer, so a
  photo look would need a generated/stock base to composite over.
- This example is what exposed (and fixed) translucent 1 px ellipse
  strokes — `fill_ellipse` now overlaps 3 px strokes at 100% opacity.
