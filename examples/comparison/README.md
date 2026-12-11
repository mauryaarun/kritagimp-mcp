# Comparison: 50 prompts rendered in GIMP and Krita

Each prompt below was rendered **twice** — once in GIMP 3 and once in
Krita 5 — through this MCP server, at 800×600, using the same
parametric scene specification translated into each app's painting
primitives (layered shapes, gradients, brush strokes). Same prompt,
same layout intent, different engines — compare fidelity, style, and
quirks per row.

Contact sheets: [GIMP](gimp_contact_sheet.png) · [Krita](krita_contact_sheet.png)

## Notes

- GIMP renderer: per-scene `run_gimp_python` with scanline
  polygon/ellipse fills and row-gradient helpers (undo disabled while
  painting).
- Krita renderer: per-scene `run_krita_python` using the Krita
  bridge's pixel-data helpers (`fill_rect`, `fill_ellipse`,
  `fill_polygon`, `paint_polyline`) on paint layers.
- Text-free prompts were chosen for fairness: Krita text layers are not
  exposed yet (GIMP has `add_text_layer`), so captions are excluded.
- Both outputs are flat-shaded illustration styles; neither engine is
  fed a photographic base here, so this compares *procedural painting*
  parity, not photo realism.

| # | Prompt | GIMP | Krita |
|---|---|---|---|
| 1 | Sunrise over purple mountains and a lake, golden sun low on the horizon | <img src="gimp/dawn-mountains.png" width="220"> | <img src="krita/dawn-mountains.png" width="220"> |
| 2 | Bright midday meadow with a single apple tree, blue sky and white clouds | <img src="gimp/midday-meadow.png" width="220"> | <img src="krita/midday-meadow.png" width="220"> |
| 3 | Orange sunset over the sea with the sun reflecting on calm water | <img src="gimp/sunset-sea.png" width="220"> | <img src="krita/sunset-sea.png" width="220"> |
| 4 | Foggy green hills with dark pine trees at dawn | <img src="gimp/misty-forest.png" width="220"> | <img src="krita/misty-forest.png" width="220"> |
| 5 | Desert sand dunes under a hot midday sun and clear blue sky | <img src="gimp/desert-dunes.png" width="220"> | <img src="krita/desert-dunes.png" width="220"> |
| 6 | Snowy valley with dark pine trees and a pale winter sun | <img src="gimp/winter-valley.png" width="220"> | <img src="krita/winter-valley.png" width="220"> |
| 7 | Autumn hills with orange, red and golden trees | <img src="gimp/autumn-hills.png" width="220"> | <img src="krita/autumn-hills.png" width="220"> |
| 8 | Small tropical island with a palm-like tree in a blue sea | <img src="gimp/tropical-island.png" width="220"> | <img src="krita/tropical-island.png" width="220"> |
| 9 | Starry night sky with moon over dark mountains and a still lake | <img src="gimp/night-lake.png" width="220"> | <img src="krita/night-lake.png" width="220"> |
| 10 | Soft rainy spring valley with grey-blue sky, green hills and light rain | <img src="gimp/spring-rain.png" width="220"> | <img src="krita/spring-rain.png" width="220"> |
| 11 | A golden-brown dog with floppy ears, red collar and tongue out, standing on grass | <img src="gimp/dog.png" width="220"> | <img src="krita/dog.png" width="220"> |
| 12 | An orange tabby cat with stripes, pointy ears and a curved tail sitting on grass | <img src="gimp/cat.png" width="220"> | <img src="krita/cat.png" width="220"> |
| 13 | A small blue songbird with an orange beak perched outdoors | <img src="gimp/songbird.png" width="220"> | <img src="krita/songbird.png" width="220"> |
| 14 | An orange goldfish with white stripes and bubbles in blue water | <img src="gimp/goldfish.png" width="220"> | <img src="krita/goldfish.png" width="220"> |
| 15 | A grey rabbit with long ears, pink inner ears and a small pink nose on grass | <img src="gimp/rabbit.png" width="220"> | <img src="krita/rabbit.png" width="220"> |
| 16 | A red fox with a white chest, pointy ears and a bushy tail in a clearing | <img src="gimp/fox.png" width="220"> | <img src="krita/fox.png" width="220"> |
| 17 | A brown bear with round ears and a tan snout standing on grass | <img src="gimp/bear.png" width="220"> | <img src="krita/bear.png" width="220"> |
| 18 | A panda with black ears, black eye patches and black limbs on green grass | <img src="gimp/panda.png" width="220"> | <img src="krita/panda.png" width="220"> |
| 19 | A brown owl with big eyes and a small orange beak perched on a branch at dusk | <img src="gimp/owl.png" width="220"> | <img src="krita/owl.png" width="220"> |
| 20 | A yellow duck with an orange beak standing by a pond | <img src="gimp/duck.png" width="220"> | <img src="krita/duck.png" width="220"> |
| 21 | A cream house with a red roof, garden, fence and apple tree | <img src="gimp/cream-house.png" width="220"> | <img src="krita/cream-house.png" width="220"> |
| 22 | A blue house with a dark roof by the sea with a stone path | <img src="gimp/blue-house.png" width="220"> | <img src="krita/blue-house.png" width="220"> |
| 23 | A red cottage with a brown roof among autumn trees | <img src="gimp/red-cottage.png" width="220"> | <img src="krita/red-cottage.png" width="220"> |
| 24 | A white modern house at dusk with warm glowing windows | <img src="gimp/modern-dusk-house.png" width="220"> | <img src="krita/modern-dusk-house.png" width="220"> |
| 25 | A yellow house surrounded by spring flowers and a white picket fence | <img src="gimp/yellow-house-flowers.png" width="220"> | <img src="krita/yellow-house-flowers.png" width="220"> |
| 26 | A brick-brown house in winter with snow on the ground | <img src="gimp/winter-house.png" width="220"> | <img src="krita/winter-house.png" width="220"> |
| 27 | A pink house with a terracotta roof under a pink sunset sky | <img src="gimp/pink-house-sunset.png" width="220"> | <img src="krita/pink-house-sunset.png" width="220"> |
| 28 | A green house tucked among dark forest trees | <img src="gimp/forest-house.png" width="220"> | <img src="krita/forest-house.png" width="220"> |
| 29 | An orange house on sand under a hot blue sky | <img src="gimp/desert-house.png" width="220"> | <img src="krita/desert-house.png" width="220"> |
| 30 | A lavender house at night with warm yellow windows and stars | <img src="gimp/lavender-house-night.png" width="220"> | <img src="krita/lavender-house-night.png" width="220"> |
| 31 | Abstract composition of coral circles and bars on deep navy | <img src="gimp/abstract-coral-navy.png" width="220"> | <img src="krita/abstract-coral-navy.png" width="220"> |
| 32 | Abstract teal and cream shapes, circles triangles and thick lines | <img src="gimp/abstract-teal-cream.png" width="220"> | <img src="krita/abstract-teal-cream.png" width="220"> |
| 33 | Abstract sunset palette, horizontal bars and a big disc | <img src="gimp/abstract-sunset-bars.png" width="220"> | <img src="krita/abstract-sunset-bars.png" width="220"> |
| 34 | Soft pastel abstract shapes on white, pink mint and butter yellow | <img src="gimp/abstract-pastel.png" width="220"> | <img src="krita/abstract-pastel.png" width="220"> |
| 35 | Dark forest abstract, deep greens with one amber focal circle | <img src="gimp/abstract-forest.png" width="220"> | <img src="krita/abstract-forest.png" width="220"> |
| 36 | Minimal abstract in black, white and one red disc | <img src="gimp/abstract-mono-red.png" width="220"> | <img src="krita/abstract-mono-red.png" width="220"> |
| 37 | Playful candy-colored abstract spirals of shapes on purple | <img src="gimp/abstract-candy.png" width="220"> | <img src="krita/abstract-candy.png" width="220"> |
| 38 | Desert dawn abstract, sand ochre and rust shapes on charcoal | <img src="gimp/abstract-desert-dawn.png" width="220"> | <img src="krita/abstract-desert-dawn.png" width="220"> |
| 39 | Cool arctic abstract, ice blue and white angular shapes | <img src="gimp/abstract-arctic.png" width="220"> | <img src="krita/abstract-arctic.png" width="220"> |
| 40 | Pop-art abstract, bold primary colors on yellow | <img src="gimp/abstract-pop.png" width="220"> | <img src="krita/abstract-pop.png" width="220"> |
| 41 | A cartoon rocket launching into space past a planet and stars | <img src="gimp/rocket-space.png" width="220"> | <img src="krita/rocket-space.png" width="220"> |
| 42 | A big pink flower with a smiling centre in a sunny garden | <img src="gimp/flower-garden.png" width="220"> | <img src="krita/flower-garden.png" width="220"> |
| 43 | A sailboat with white and red sails on a blue sea | <img src="gimp/sailboat-sea.png" width="220"> | <img src="krita/sailboat-sea.png" width="220"> |
| 44 | A red cartoon car on a road under a blue sky | <img src="gimp/red-car.png" width="220"> | <img src="krita/red-car.png" width="220"> |
| 45 | A colorful hot air balloon floating over green fields and clouds | <img src="gimp/hot-air-balloon.png" width="220"> | <img src="krita/hot-air-balloon.png" width="220"> |
| 46 | A red bicycle in a park with green grass | <img src="gimp/bicycle-park.png" width="220"> | <img src="krita/bicycle-park.png" width="220"> |
| 47 | A red umbrella in blue rain with puddles | <img src="gimp/umbrella-rain.png" width="220"> | <img src="krita/umbrella-rain.png" width="220"> |
| 48 | A snowman with red scarf and black hat between pine trees at night | <img src="gimp/snowman.png" width="220"> | <img src="krita/snowman.png" width="220"> |
| 49 | A red and white striped lighthouse on rocks by the sea shining its beam | <img src="gimp/lighthouse.png" width="220"> | <img src="krita/lighthouse.png" width="220"> |
| 50 | A lone apple tree in a sunny meadow with birds in the sky | <img src="gimp/lone-tree.png" width="220"> | <img src="krita/lone-tree.png" width="220"> |
