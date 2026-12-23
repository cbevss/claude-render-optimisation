---
name: render-optimisation
description: "Cuts and predicts render time: samples frames to estimate the whole job, budgets shots, plans chunks, resumes Blender renders, finds missing or corrupt frames, measures Remotion concurrency and FFmpeg presets. Use when a render is too slow, will miss a deadline, crashed partway or left bad frames. Not for Cycles quality settings (blender-cycles-rendering), encoding presets (ffmpeg-production) or defect inspection (visual-quality-assurance)."
license: MIT
compatibility: "Python 3.10+ for the scripts; Blender 5.x to render (tested on 5.3.1); FFmpeg on PATH for encode benchmarks; Node.js and Remotion 4 only for the Remotion example."
metadata:
  author: cbevss
  version: "1.0.0"
  collection: cinematic-production-skills
  category: production
---

# Render optimisation

Get the picture finished on time without giving up the look. Core principle: **measure a
sample, predict the whole job, then change one lever at a time against a reference**.
Never state a render time or a speed-up that was not timed on the machine in question.

## Settle first

Inspect before asking: the `.blend` or composition (resolution, frame range, fps, output
format, samples, noise threshold, denoiser, persistent data), baked caches, hardware,
free disk space and any existing frames or logs. Then ask only what changes the plan:

1. When must the frames exist, and how many hours a day can the machine render?
2. What may not change (resolution, a specific effect, approved noise character)?
3. How many rounds of changes are expected?

## Choose the approach

| Need | Use | Avoid |
|---|---|---|
| "How long will it take?" | sample 6-10 warm frames across the range, then `estimate_render.py` | multiplying one test frame, or the first frame, by the frame count |
| "Will it fit?" | `budget.py` with re-renders and a reserve | a schedule that renders each shot once |
| Long sequence | image sequence + `run_chunks.py` | rendering straight to a video file |
| Crashed or partial render | `find_bad_frames.py`, rerun the same command | trusting that existing files are good |
| Too slow | workflow E in `references/workflows.md` | lowering resolution first |
| Iterating on a look | preview ladder (workflow B) | final settings for timing questions |
| Remotion slow | benchmark concurrency, then cut GPU-effect cost | trusting the default (half the CPU threads, at most 8) or assuming more tabs are faster |
| Several machines | `run_chunks.py --only-worker N` per machine for one shot; Flamenco for a standing farm | two machines on the same frames |

## Workflow

1. **Set the target.** Frames, size, format, delivery time. Exit: written down, output is an image sequence.
2. **Sample.** `render_sequence.py --sample 8` at final settings, into a new folder for every sample. Exit: log holds 6 or more warm frames; one viewed at 100 %.
3. **Estimate.** `estimate_render.py --deadline H`. Exit: planning figure and its warnings reported to the user.
4. **If it does not fit,** apply levers in order (workflow E), re-sampling after each into a fresh folder, comparing with a high-sample reference. Exit: fits, or the shortfall is stated with options.
5. **Plan and render.** `plan_chunks.py`, then `run_chunks.py --stall-seconds` at 4x the slowest sample. Exit: exit code 0.
6. **Verify.** `find_bad_frames.py --frames --size --newer-than`. Exit: exit code 0 and every suspect frame looked at.
7. **Close the loop.** Compare actual with estimated; put the real seconds per frame in the budget.

## Rules and reasons

1. Never time the first frame of a process: it pays for kernels, BVH and textures.
2. Sample across the timeline: cost changes with what the camera sees. The bundled shot varies from about 3 to 5 s between frames.
3. Report the estimate with its range and safety factor; the interval covers sampling error only, not a busy or throttling machine.
4. Halving Monte Carlo noise costs four times the samples, so buy the last step of quality only where it shows.
5. Try noise threshold and fewer samples with denoising before reducing resolution; compare both at equal time.
6. Render frames, encode afterwards. A killed video render loses everything.
7. A file that exists is not a finished frame: a crash leaves empty or cut files, and Blender's Overwrite-off keeps them.
8. Never mix settings inside a shot; the noise changes at the join.
9. Bake simulations before chunking or resuming.
10. Do not use a per-frame time limit to set quality: results then depend on machine load.
11. Judge denoising and sample cuts in motion; OpenImageDenoise is not temporally stable.
12. Do not kill processes or clear folders that this job did not create.

## Failure, cause, fix

| Failure | Cause | Fix |
|---|---|---|
| Estimate far too low | one frame or cold frame timed | sample again, warm, across the range |
| Deadline missed despite good estimate | re-renders not budgeted | budget 2 to 3 full renders and a 30 % reserve |
| Black or half frames in the edit | existence treated as success | `find_bad_frames.py` before encoding |
| Resume refused | settings or scene changed | new folder, or override only for pixel-neutral edits |
| Seam between chunks | unbaked simulation or differing settings | bake; same build and settings everywhere |
| Remotion slower with more tabs | contention | use the benchmarked value |

More in `references/troubleshooting.md`.

## Acceptance criteria

- Estimate came from 6 or more warm frames spread over the range, at final settings.
- Plan figure (upper bound x safety) is inside the deadline, or the user accepted the shortfall.
- `find_bad_frames.py` exits 0 for the full range at the expected size.
- Any quality reduction was compared with a reference and signed off.
- Actual time is reported next to the estimate.

## Scripts

Run with `python`; `render_sequence.py` runs inside Blender. `--help` on each.

```bash
# time a sample (8 frames plus one warm-up), inside Blender
blender -b shot.blend --python-exit-code 1 --python "${CLAUDE_SKILL_DIR}/scripts/render_sequence.py" -- --output renders/sample --sample 8
# predict the whole range
python "${CLAUDE_SKILL_DIR}/scripts/estimate_render.py" --log renders/sample/render_log.jsonl --frames 1-240 --deadline 10
# balanced chunks
python "${CLAUDE_SKILL_DIR}/scripts/plan_chunks.py" --frames 1-240 --log renders/sample/render_log.jsonl --launch-overhead 20 --out plan.json
# supervised, resumable render (retries crashes, kills stalls; Ctrl+C stops it cleanly)
python "${CLAUDE_SKILL_DIR}/scripts/run_chunks.py" --blend shot.blend --plan plan.json --output renders/shot --stall-seconds 900
# check the sequence
python "${CLAUDE_SKILL_DIR}/scripts/find_bad_frames.py" renders/shot --frames 1-240 --size 1920x1080
# worksheet
python "${CLAUDE_SKILL_DIR}/scripts/budget.py" my-job.json
# encoder speed, size and SSIM on your footage
python "${CLAUDE_SKILL_DIR}/scripts/encode_benchmark.py" --input "renders/shot/frame_%04d.png" --fps 24
```

`renderlib.py` (ranges, estimation, planning) and `framecheck.py` (PNG, EXR, JPEG
integrity) are importable libraries. `run_chunks.py` finds Blender through `--blender`
or the `BLENDER` variable. `render_sequence.py` turns persistent data on unless told
`--persistent-data off`; pass overrides (`--samples`, `--noise-threshold`,
`--resolution-percentage`, `--denoise`, `--format`, `--cycles-device`) identically to
the sample and to the final run, where they follow a second `--` on `run_chunks.py`.

## Read when

| File | Open when |
|---|---|
| `references/fundamentals.md` | estimating, explaining scaling, computing chunk size or budget, profiling |
| `references/workflows.md` | running a job: previews, denoising choice, resume, deadline rescue, Remotion, encoding, caching |
| `references/measurements.md` | needing measured numbers for samples, threshold, resolution, denoising, persistent data, Remotion, encoders |
| `references/advanced-techniques.md` | heavy sections, region re-renders, several workers, verification limits |
| `references/troubleshooting.md` | something failed or behaves oddly |
| `references/quality-control.md` | before committing machine time and before handover |
| `references/compatibility.md` | another Blender version, GPU or operating system |
| `references/sources.md` | checking where a claim comes from |
| `templates/budget.json`, `templates/budget.schema.json` | filling the worksheet |
| `examples/basic/README.md` | first estimate, no Blender needed |
| `examples/intermediate/README.md` | chunked render with a real kill and resume |
| `examples/advanced/README.md` | trade-off, Remotion and encoder measurements |

## Related skills

`blender-cycles-rendering` (sampling, denoising and light paths in depth),
`blender-python` (bpy and headless scripting), `ffmpeg-production` (delivery encodes),
`visual-quality-assurance` (defects in the picture), `fluid-simulation` (baking before
chunked renders). If one is not installed, say where the boundary is and continue with
the basics here.
