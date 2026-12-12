# Krita animation: bouncing ball

![Frame 0 — ball on the ground](frame_0000.png)
![Frame 2 — ball at the top of the bounce](frame_0002.png)
![Frame 6 — ball mid-bounce](frame_0006.png)

Native Krita document: [bouncing_ball.kra](bouncing_ball.kra)
(open it in Krita and scrub the timeline / press Play).

## Prompt

> create a bouncing ball animation in Krita, 12 frames at 12 fps,
> orange ball on green ground, save as .kra

## How it was made

Krita's Python API has no keyframe-creation calls for paint layers
(verified against the installed `krita.pyi` stub: only
`enableAnimation`, `hasKeyframeAtTime`, `pixelDataAtTime`), so the
supported scripting path is used:

1. `krita_create_bouncing_ball_animation` paints each frame (ball on a
   sine-bounce arc, shadow shrinking as it rises) into a temporary
   document and exports `frame_XXXX.png` per frame.
2. A fresh animated document is created (`krita_create_animation`:
   fps + playback range + animation-enabled layer).
3. `krita_import_frames` calls `Document.importAnimation(files, 0, 1)`,
   landing 12 real keyframes (verified with `krita_animation_info`).
4. The document is saved as native `.kra`;
   `krita_export_frames` re-exports any frame range as PNGs.

## Notes

- Playback-range end times are end-exclusive in frames, but
  `importAnimation` may rewrite the range (centiseconds) — frame
  export defaults to the last actual keyframe to stay exact.
- `krita_close_image` marks the document saved before closing so
  Krita's save-changes dialog never blocks the bridge.
