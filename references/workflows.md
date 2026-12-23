# Workflows

## Contents

- [A. From "is this possible?" to a schedule](#a-from-is-this-possible-to-a-schedule)
- [B. The preview ladder](#b-the-preview-ladder)
- [C. Denoising decision](#c-denoising-decision)
- [D. Rendering a sequence that survives crashes](#d-rendering-a-sequence-that-survives-crashes)
- [E. Deadline rescue](#e-deadline-rescue)
- [F. Remotion renders](#f-remotion-renders)
- [G. Encoding time](#g-encoding-time)
- [Caching, in the order to try it](#caching-in-the-order-to-try-it)

`$SKILL` below is the installed skill folder.

## A. From "is this possible?" to a schedule

1. List shots with frame counts, resolution, frame rate and delivery date. Copy
   `templates/budget.json`.
2. For each shot, render a timing sample at final settings:

   ```bash
   blender -b shot010.blend --python-exit-code 1 --python "$SKILL/scripts/render_sequence.py" -- \
       --output renders/sample010 --sample 8
   ```

3. Estimate: `python "$SKILL/scripts/estimate_render.py" --log renders/sample010/render_log.jsonl --frames 1-240`.
4. Put the mean seconds per frame into the worksheet with `"measured": true` and run
   `python "$SKILL/scripts/budget.py" my-job.json`.
5. If it does not fit, use workflow E before rendering anything.

Exit check: every shot in the worksheet is measured, and the total fits with the
reserve.

## B. The preview ladder

Never spend final-quality time to answer a question a cheaper render answers. Go up one
rung only when the question of the rung below is signed off.

| Rung | Question | How | Relative cost |
|---|---|---|---|
| Viewport playblast or Workbench | timing, framing, camera path | render with Workbench | very small |
| EEVEE pass | lighting direction, rough materials | EEVEE, same camera | small |
| Cycles stills | look, noise, materials | 3 to 5 frames at 100 %, final settings | a handful of frames |
| Cycles every 8th frame | animation in the real renderer, problem frames | `--frames 1-240x8 --resolution-percentage 50` | about 1/32 of final (1/8 of frames, 1/4 of pixels) |
| Full-resolution region | fine detail, fireflies in one area | render region, crop to region | area share |
| Final | delivery | full range | 1 |

Keep previews in different folders from finals. The manifest written by
`render_sequence.py` refuses to resume a preview folder with final settings.

EEVEE and Cycles do not match; do not approve glass, caustic-like effects or indirect
light from an EEVEE preview.

## C. Denoising decision

| Situation | Choice |
|---|---|
| Still or short shot, detail-critical product surface | more samples first, then OpenImageDenoise with albedo and normal passes, high quality |
| Animation with fine texture or grain | lower the noise threshold until the denoiser has little to do; check in motion |
| Previews | denoise on, fast quality, low samples |
| Need to adjust or re-run denoising later | render `Denoising Data` passes into multilayer EXR and denoise in the compositor |
| Flicker or "boiling" in flat areas of an animation | more samples or lower threshold; the OIDN documentation states its ray tracing filter is not temporally stable |

Judge denoising on a moving clip of at least 12 consecutive frames. A clean still can
boil in motion. Sampling and denoiser settings in depth belong to
`blender-cycles-rendering`.

## D. Rendering a sequence that survives crashes

1. Render to an image sequence, never straight to a video file. A killed video render
   leaves one unusable file; a killed sequence leaves all finished frames.
2. Plan: `python "$SKILL/scripts/plan_chunks.py" --frames 1-720 --log renders/sample010/render_log.jsonl --launch-overhead 20 --workers 1 --out plan.json`.
3. Run:

   ```bash
   python "$SKILL/scripts/run_chunks.py" --blend shot010.blend --plan plan.json \
       --output renders/shot010 --stall-seconds 1200
   ```

   Set `--stall-seconds` to at least four times the slowest sampled frame. Anything
   after `--` goes to the renderer, for example `-- --format OPEN_EXR`.
   `--start-timeout` does the same for a launch that hangs while loading; set it well
   above the longest load, and leave it off if launches wait in a queue.
4. After a reboot, power cut or Ctrl+C, run the same command again. Valid frames are
   skipped. If the `.blend` was saved in between, the run is refused: decide whether the
   edit changes pixels.
5. Verify before encoding:
   `python "$SKILL/scripts/find_bad_frames.py" renders/shot010 --frames 1-720 --size 1920x1080 --newer-than shot010.blend`.
6. Look at every frame it lists as `suspect` (small for its sequence: often black, or
   a missing texture or object).

Blender's own farm method is Overwrite off plus Placeholders on: each machine creates
an empty file for the frame it takes, and others skip it. It needs no extra tools, but
a machine that dies leaves an empty or partial file that every later run also skips.
Tested on 5.3.1 with a zero-byte and a cut-off file: both were left as they were. After
such a run, delete what `find_bad_frames.py` reports, then render again.

Frames are rendered individually with `frame_set`. Particle, cloth, fluid and
simulation-node results must be baked to disk first, or a chunk that starts at frame
481 will not match one that played from frame 1.

## E. Deadline rescue

Apply in this order and re-time one heavy frame after each step. The list runs from
least visible to most visible.

1. Turn on persistent data; render in longer chunks.
2. Remove cost nobody sees: unused passes, subdivision beyond one polygon per pixel,
   off-screen heavy objects, 8K textures on small props (Simplify texture size limit).
3. Noise threshold up one step (0.01 to 0.02), keeping denoising; review in motion.
4. Cap bounces where a reference comparison shows no change.
5. Split static from moving: with a locked camera, render the background once and
   composite the animated element over it.
6. Render on twos (every second frame) only for stylised work, or interpolate slow,
   simple motion. State this to whoever signs off.
7. Render at 75 % or 67 % and upscale. Compare at 100 % view first: thin lines, small
   type and texture grain suffer. In the measured test it lost to fewer samples at
   full resolution (`references/measurements.md`).
8. Cut frames from the edit, shorten the shot, or move the delivery.

Do not change sampling, seed or resolution in the middle of a shot: the noise texture
changes visibly at the join. Re-render the whole shot.

## F. Remotion renders

1. Benchmark on the machine that will render: `npx remotion benchmark <entry> <id> --concurrencies=1,2,4,8 --runs=3`.
   `--concurrency` is the number of browser tabs rendering frames. The default is half
   of the CPU threads, capped at 8. More is not always faster, and it costs memory;
   include 1 in the benchmark.
2. Keep `--image-format=jpeg` (the default) unless transparency is needed; the Remotion
   performance page says PNG is slower.
3. Replace expensive GPU effects (WebGL, canvas, blur, shadow, gradient) with
   pre-rendered images when rendering on a machine without a GPU. With a GPU and WebGL
   or Three.js content on Remotion 4, set `--gl=angle` on a desktop or `--gl=angle-egl`
   on a cloud instance; `angle` is known to leak memory, so split long renders with
   `--frames`.
4. `--x264-preset` trades encode time for size; it does not change the frame rendering
   time, which usually dominates.
5. Iterate with `--frames=30-60` and `--scale=0.5`.
6. Video inputs: `--offthreadvideo-cache-size-in-bytes` and
   `--media-cache-size-in-bytes` default to half of available memory; lower them if the
   render swaps, raise them if frames are re-decoded.
7. `--hardware-acceleration` defaults to `disable`; it affects encoding only.

Licence: Remotion is free for individuals and for-profit organisations with up to 3
employees, and for non-profits (some kinds need written permission); larger companies
need a company licence. Check <https://www.remotion.dev/docs/license/faq> before
commercial use.

## G. Encoding time

Encoding is usually a small part of a 3D job and can be a large part of a Remotion or
FFmpeg-only job. x264 presets from fastest to slowest: ultrafast, superfast, veryfast,
faster, fast, medium (default), slow, slower, veryslow; x265 uses the same names;
SVT-AV1 uses 0 to 13 with higher numbers faster (13 is for debugging). At a fixed CRF a faster preset mainly
changes size (and somewhat quality). Measure on your footage:

```bash
python "$SKILL/scripts/encode_benchmark.py" --input "renders/shot010/frame_%04d.png" --fps 24
```

Use a fast preset for review copies and the slow one once, for delivery. Delivery
settings themselves belong to `ffmpeg-production`.

## Caching, in the order to try it

| Cache | Saves | Cost or catch |
|---|---|---|
| Persistent Data (Render properties, Performance) | sync and BVH work between frames | more memory; the manual notes only one view layer's data is kept |
| Texture cache (`.tx` files, Blender 5.x Performance panel) | memory and start-up with many image textures | disk space, small render cost |
| Baked simulations and geometry caches | re-simulating, and frame independence | disk space; rebake after changes |
| Multilayer EXR with the passes compositing needs | re-rendering to change grade, glow or balance | large files; decide passes before the render |
| Static plates | re-rendering what does not move | only with a locked camera and no interaction |
| Remotion bundle and media caches | re-bundling, re-decoding video | memory |
