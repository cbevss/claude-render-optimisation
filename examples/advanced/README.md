# Advanced: measure the trade-offs before cutting quality

The questions a commercial asks when the schedule does not fit: which quality lever
costs least, how Remotion should be run, and which encoder preset to use for review
copies. Results are discussed in `../../references/measurements.md`.

## Cycles: samples, threshold, resolution, bounces, persistent data

```bash
blender -b -t 4 --python-exit-code 1 --python examples/demo_scene.py -- --out out/demo.blend
blender -b out/demo.blend -t 4 --python-exit-code 1 --python examples/advanced/measure_tradeoffs.py -- --output out/tradeoffs
blender -b out/demo.blend -t 4 --python-exit-code 1 --python examples/advanced/measure_tradeoffs.py -- --output out/tradeoffs --reference-only --reference-samples 4096
python examples/advanced/score_tradeoffs.py out/tradeoffs --chart out/tradeoffs.png
```

The 1024-sample reference is replaced by a 4096-sample one because a noisy
reference changes the ranking. Expect tens of minutes of CPU time in total. `tradeoffs-results.json` holds the
recorded run.

## Remotion: concurrency on two opposite workloads

```bash
cd examples/advanced/remotion
npm install
node measure.mjs --concurrency 1,2 --runs 3 --out results.json
```

Set `CHROME` to a Chrome executable to avoid Remotion downloading its own browser.
`EndCard` is heavy to paint; `Computed` spends 80 ms of script per frame. Recorded in
`remotion/results.json`: concurrency 2 was slower for the first and faster for the
second. Check the Remotion licence before commercial use.

## FFmpeg: presets

```bash
python scripts/encode_benchmark.py --input "out/full/frame_%04d.png" --fps 24 --threads 4
```

The recorded run (`encode-results.json`) used the 48 rendered frames scaled to
1280x720.

## Budget worksheet

```bash
python scripts/budget.py templates/budget.json
```

The fictional job does not fit (exit code 1); the ceiling column shows what each shot
may cost per frame.

Status: Tested. Blender 5.3.1 Cycles CPU, Remotion 4.0.551 with Chrome headless,
FFmpeg 9.1, Node.js 26, Windows 11.
