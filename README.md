<p align="center">
  <img src="assets/banner.svg" alt="Render Optimisation: Finish the render on time without giving up the look" width="100%">
</p>

# Render Optimisation

> With this skill installed, Claude can predict how long a render will take, fit it to a deadline, run it so that a crash costs one frame, and prove the frames are all there.

[![Validate](https://github.com/cbevss/claude-render-optimisation/actions/workflows/validate.yml/badge.svg)](https://github.com/cbevss/claude-render-optimisation/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/cbevss/claude-render-optimisation?sort=semver)](https://github.com/cbevss/claude-render-optimisation/releases)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-informational)](https://agentskills.io)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-skill-8A63D2)](https://code.claude.com/docs/en/skills)

Most render trouble is planning trouble: nobody timed a representative sample, the
schedule assumed each shot renders once, and a crash at frame 900 was found in the edit.
This skill gives Claude a procedure and tools for those three problems, plus measured
trade-offs for Blender Cycles, Remotion and FFmpeg.

![Sampled frames against the full render, and estimate against actual](assets/previews/estimate-vs-actual.png)

Produced by `examples/basic/plot_estimate.py` from logs of a real run (Blender 5.3.1
Cycles CPU): 8 sampled frames predicted 196 s with a planning figure of 257 s; the 48
frames took 221 s. The sample missed a slow stretch at frames 13 to 17.

## What it does

- Times a sample spread across the timeline and estimates the total with an interval, a safety factor and a deadline check.
- Fills in a shot budget that counts re-renders and a reserve, and gives each shot a ceiling in seconds per frame.
- Plans chunks of equal predicted cost, renders them with retries and stall detection, and resumes without repeating finished frames.
- Writes each Blender frame to a scratch name, verifies it, then moves it into place; refuses to resume if settings changed.
- Finds missing, empty, truncated, corrupt, wrong-sized, stale and suspiciously small frames (PNG, OpenEXR, JPEG).
- Benchmarks FFmpeg presets on your footage, and guides Remotion concurrency.

## Use cases

- A 30-second product film is due on Friday and one shot takes nine minutes a frame.
- An overnight render died and you need to know exactly which frames to redo.
- Deciding whether to cut samples, raise the noise threshold or render smaller and upscale.
- A Remotion export is slow and raising concurrency did not help.
- Quoting how long a client's change will take before agreeing to it.

## Install

Requires [Claude Code](https://code.claude.com/docs/en/setup). The commands use the [`skills` CLI](https://github.com/vercel-labs/skills), which needs Node.js 22.20 or newer.

Every project on this machine:

```bash
npx skills add cbevss/claude-render-optimisation --agent claude-code --global --yes
```

One project (run in the project root):

```bash
npx skills add cbevss/claude-render-optimisation --agent claude-code --yes
```

Without Node.js, clone the repository into your skills folder under the skill's name:

```bash
git clone https://github.com/cbevss/claude-render-optimisation.git ~/.claude/skills/render-optimisation
```

On Windows PowerShell use `git clone https://github.com/cbevss/claude-render-optimisation.git "$HOME\.claude\skills\render-optimisation"`. For a single project, clone into `.claude/skills/render-optimisation` inside it.

Start a new Claude Code session, or run `/reload-skills`, then type `/render-optimisation`.

To update: `npx skills update render-optimisation --global`. To remove: `npx skills remove render-optimisation --global --agent claude-code`.

To install the whole collection, see [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Use

Claude loads the skill when a request is about render time, deadlines, crashed renders
or bad frames; or call it with `/render-optimisation`.

```text
How long will shot010.blend take for frames 1-720? Sample it first.
This has to be done by 9 am and the machine has 14 hours. What do we change?
The overnight render stopped somewhere. Find the bad frames and finish it.
Render this shot in chunks that survive a reboot.
Is it better to drop to 67 percent and upscale, or lower samples? Measure it.
My Remotion export got slower when I raised concurrency. Why, and what value should I use?
Make a render budget for these five shots with two rounds of client changes.
```

## Example output

`python scripts/budget.py templates/budget.json` on the fictional kettle advert:

| Shot | Frames | s/frame | Full renders | Machine time | Share | Ceiling s/frame |
|---|---:|---:|---:|---:|---:|---:|
| 010 hero turntable | 150 | 210 | 2.5 | 21 h 55 min | 25% | 95.1 |
| 020 steam close-up * | 100 | 540 | 3 | 45 h 02 min | 52% | 244.6 |
| 030 kitchen wide * | 200 | 160 | 2 | 17 h 49 min | 21% | 72.5 |
| 040 logo end card * | 75 | 25 | 3 | 1 h 35 min | 2% | 11.3 |

Needed 86 h 22 min of 39 h 12 min usable (220%, after a 30% reserve): DOES NOT FIT. An
asterisk marks a seconds-per-frame figure that was not measured.

The test shot used for the measurements (frames 1, 24 and 48), rendered by
`examples/demo_scene.py` and `scripts/render_sequence.py` (Blender 5.3.1) and
tiled by `examples/basic/contact_strip.py`:

![Three frames of the procedural test shot](assets/previews/test-shot.jpg)

What each extra second bought on one frame, from `examples/advanced/measure_tradeoffs.py`
and `score_tradeoffs.py` (Blender 5.3.1, FFmpeg 9.1, matplotlib):

![Time against SSIM for samples, thresholds and resolutions](assets/previews/tradeoffs.png)

These are one small scene without fine texture; see `references/measurements.md` before
drawing conclusions for another.

## Compatibility

| Item | Status |
|---|---|
| Blender 5.3.1, Cycles CPU, Windows 11 | Tested |
| Remotion 4.0.551, concurrency 1 and 2 | Tested |
| FFmpeg 9.1 software encoders | Tested |
| GPU rendering, hardware encoders | Documented, not tested |
| Blender 4.2 to 4.5 | Documented, not tested |
| Linux and macOS rendering | Documented, not tested |

The full matrix is in `references/compatibility.md`.

## Requirements

To use the guidance: Claude Code.

To run the scripts:

- Python 3.10 or newer (tested with 3.13); the planning, estimating, budget and frame checks use the standard library only.
- Blender 5.x for `render_sequence.py` and `run_chunks.py` (tested with 5.3.1).
- FFmpeg for `encode_benchmark.py` and `score_tradeoffs.py` (tested with 9.1).
- matplotlib for the two charts.
- Node.js and the pinned packages in `examples/advanced/remotion` for the Remotion example. Remotion needs a paid company licence for for-profit organisations with more than 3 employees; see the [licence FAQ](https://www.remotion.dev/docs/license/faq).

## Repository structure

```text
SKILL.md                     what Claude reads first
references/                  time model, workflows, measurements, QC, troubleshooting, sources
scripts/estimate_render.py   total time from sampled frames
scripts/plan_chunks.py       cost-balanced chunk plan
scripts/render_sequence.py   resumable verified renderer (runs inside Blender)
scripts/run_chunks.py        supervisor: retries, stall kill, resume
scripts/find_bad_frames.py   sequence check
scripts/budget.py            shot budget worksheet
scripts/encode_benchmark.py  FFmpeg preset timing, size, SSIM
scripts/renderlib.py         ranges, estimation and planning
scripts/framecheck.py        PNG, OpenEXR and JPEG integrity
scripts/validate.py          repository checks
examples/                    basic estimate, kill and resume, trade-off measurements
templates/                   budget worksheet and its schema
tests/                       pytest suite
assets/                      banner and previews produced by this code
```

## Testing and validation

```bash
python -m pip install -r tests/requirements.txt
python scripts/validate.py
python -m pytest tests -q
```

The tests cover frame ranges, the estimator against a hand-calculated case, chunk
coverage and balance, truncation and damage detection for PNG and EXR, every command's
`--help`, the supervisor after a crash, a stall, an interrupt and a changed scene file (with a stand-in for Blender),
and the budget arithmetic. Two more tests need real tools: an FFmpeg benchmark on a
generated clip, and a Blender render, damage, resume and refusal cycle. Set `BLENDER`
to the executable if it is not on PATH.

Local run on Windows 11 with Python 3.13, Blender 5.3.1 and FFmpeg 9.1: 59 passed,
0 failed, 0 skipped. CI runs the validator and the tests on Ubuntu without Blender or
FFmpeg, so those two are skipped there.

Not tested: GPU rendering, operating systems other than Windows, Blender versions other
than 5.3.1, a real hung Blender process, and several machines.

## Troubleshooting

| Problem | Fix |
|---|---|
| `blender` not found by `run_chunks.py` | pass `--blender` or set `BLENDER` |
| `refusing to resume` | settings or the file changed; render to a new folder |
| Output format is a video | add `-- --format PNG` and encode afterwards |
| Estimate too low | sample more frames, including the heavy section |
| Rerun skips broken frames (Blender's own animation render) | `find_bad_frames.py`, delete those, render again |

More in `references/troubleshooting.md`.

## FAQ

**Does it change my render settings?** Those you pass as overrides, plus persistent data,
which is on unless you pass `--persistent-data off`. All in memory; the `.blend` is not
saved.

**Why frame by frame instead of Blender's animation render?** To time each frame, verify
it before it gets its final name, and resume exactly.

**Can it use two machines?** Plan with `--workers 2`, run `run_chunks.py --only-worker 0`
on one and `1` on the other, and merge the folders. It does not manage a network; for a
standing farm use [Flamenco](https://flamenco.blender.org/).

**Is SSIM enough to approve a setting?** No. It is a screen; approval is a moving clip at
full size.

## Known limitations

- The estimate assumes the machine behaves during the run as it did during the sample.
- A damaged byte inside an EXR pixel chunk is not detected; JPEG pixels are not decoded.
- Frames are rendered through `frame_set`, so simulations must be baked.
- The manifest records main render settings and the file's size and time, not edits to linked libraries or textures.
- Compositor File Output nodes write their own files, which are not verified or resumed.
- All measurements come from one small CPU scene and short videos.

## Related skills

- [blender-cycles-rendering](https://github.com/cbevss/claude-blender-cycles-rendering): sampling, denoising and light-path quality in depth.
- [blender-python](https://github.com/cbevss/claude-blender-python): headless scripting and the bpy API.
- [ffmpeg-production](https://github.com/cbevss/claude-ffmpeg-production): delivery encoding presets.
- [visual-quality-assurance](https://github.com/cbevss/claude-visual-quality-assurance): defects in the picture itself.
- [fluid-simulation](https://github.com/cbevss/claude-fluid-simulation): simulation and baking.

The whole collection: [Cinematic Production Director](https://github.com/cbevss/claude-cinematic-production-director).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for how to report problems and propose changes.

If this skill saves you time, a star helps other people find it.

## License

[MIT](LICENSE). The test scene and all previews are generated by code in this repository.
Remotion, Blender and FFmpeg have their own licences.
