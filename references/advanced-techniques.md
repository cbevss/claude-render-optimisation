# Advanced techniques

## Contents

- [Certainty stratum for heavy moments](#certainty-stratum-for-heavy-moments)
- [Cost-balanced chunks](#cost-balanced-chunks)
- [Time limit as a guard, not a quality setting](#time-limit-as-a-guard-not-a-quality-setting)
- [Re-render only the damaged part of the picture](#re-render-only-the-damaged-part-of-the-picture)
- [Re-estimate while rendering](#re-estimate-while-rendering)
- [Several workers](#several-workers)
- [Verification that means something](#verification-that-means-something)

## Certainty stratum for heavy moments

A systematic sample can step straight over a 12-frame burst of volume or motion blur.
Treat known-heavy sections as their own population: estimate them separately and add.

```bash
python "$SKILL/scripts/estimate_render.py" --log smooth.jsonl --frames 1-399,436-720
python "$SKILL/scripts/estimate_render.py" --log burst.jsonl  --frames 400-435
```

One log per section keeps the interpolation from bleeding heavy cost into cheap frames.

## Cost-balanced chunks

Equal frame counts make unequal chunks when cost ramps across a shot. `plan_chunks.py`
interpolates the sampled costs, cuts contiguous chunks of equal predicted seconds, and
assigns the longest chunk first to the least loaded worker. Contiguous ranges keep
persistent data useful and make a failed chunk easy to read.

## Time limit as a guard, not a quality setting

`cycles.time_limit` stops sampling after a number of seconds (the manual notes it does
not include pre-render processing). It bounds the schedule, but the samples reached then
depend on the machine and on what else it is doing, so noise can differ between frames
and between workers, and a resume on another computer can produce a different look.
Use it for previews and as a generous ceiling against runaway frames. Set quality with
the noise threshold and max samples.

## Re-render only the damaged part of the picture

When one object needs a fix and the camera and lighting on everything else are
unchanged:

1. Set the render region around the changed pixels for the whole frame range, with
   some margin for denoiser context, reflections and shadows.
2. Render to a new folder; keep crop off so the region lands at the right position.
3. Composite over the original sequence with a soft-edged matte.

This is safe only if the change cannot affect pixels outside the region: a brighter
object, a moved shadow caster or anything seen in reflections breaks it. Compare the
region border in motion. Compositing method belongs to `video-compositing`.

## Re-estimate while rendering

The same log drives the estimate during the run. Point `estimate_render.py` at
`renders/shot010/render_log.jsonl`: every finished frame tightens it. Compare after the
first chunk; if the mean has moved by more than the safety factor, re-plan the remainder
with `--done-dir` so that finished frames are left out:

```bash
python "$SKILL/scripts/plan_chunks.py" --frames 1-720 --done-dir renders/shot010 \
    --log renders/shot010/render_log.jsonl --launch-overhead 20 --out plan-rest.json
```

## Several workers

- **One machine, one GPU:** run one Blender process. Two processes share the same
  compute and each pays its own memory.
- **One machine, many CPU cores, light frames:** two processes with `--threads` set to
  half the cores can beat one, because scene sync and saving are partly serial. Measure;
  it is not guaranteed, and memory doubles.
- **Several machines:** plan with `--workers` set to the machine count, then run
  `run_chunks.py --plan plan.json --only-worker 0` on the first, `1` on the second, and
  so on. Give each its own output folder and merge afterwards, with the same Blender
  version, add-ons and files. The plan assumes equal machines. Do
  not assume CPU and GPU give identical pixels: test one frame on each before mixing
  them, and never split one shot across different Blender versions.

`run_chunks.py --workers` runs processes on one machine; it is not a network farm. When
machines come and go, jobs queue behind each other or several people submit, use a
render manager. [Flamenco](https://flamenco.blender.org/) is the Blender project's own:
free, self-hosted, one manager plus workers sharing storage. Estimate and verify with
this skill either way.

## Verification that means something

A file that exists is not a finished frame. A crash can leave a zero-byte placeholder,
a PNG without its end chunk, or an EXR whose offset table still holds zeros.

| Check | PNG | OpenEXR | JPEG |
|---|---|---|---|
| Truncation | every chunk length, IEND present | offset table non-zero, every chunk inside the file | end marker |
| Damage | chunk CRCs, pixel stream length | offsets and sizes plausible; payload bytes are not decoded | none beyond markers |
| Dimensions | IHDR | dataWindow | frame header |

So a flipped bit inside an EXR payload is not detected. For irreplaceable EXR renders,
also open them in the compositing tool, or keep a second copy and compare hashes.
`render_sequence.py` writes into `.partial/` and renames into place after the check, so
a final file name only ever holds a verified frame.
