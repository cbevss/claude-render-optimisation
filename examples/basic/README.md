# Basic: estimate a render before committing to it

Demonstrates predicting a 48-frame render from 8 sampled frames, then comparing with
what the full render took. No Blender is needed: the two logs beside this file were
written by `render_sequence.py` on the test shot.

From the repository root:

```bash
python scripts/estimate_render.py --log examples/basic/sample_log.jsonl --frames 1-48
python examples/basic/plot_estimate.py --out out/estimate.png   # needs matplotlib
```

Expected output:

```text
frames             48  from 8 warm samples
seconds per frame  mean 4.10  range 2.95 to 4.94
render             3.3 min  (95 % sampling interval +/- 26.9 s)
overhead           0.0 s over 1 launch(es)
plan for           4.3 min wall clock on 1 worker(s), upper bound x 1.15
```

The full render (`full_log.jsonl`) took 220.5 s: above the 196 s point estimate, inside
the sampling interval and below the 257 s planning figure. Its frames 13 to 17 were far
slower than any sampled frame. Other work was running on the machine and the cause was
not established, which is what the safety factor is for.

To make your own logs:

```bash
blender -b -t 4 --python-exit-code 1 --python examples/demo_scene.py -- --out out/demo.blend
blender -b out/demo.blend -t 4 --python-exit-code 1 --python scripts/render_sequence.py -- --output out/sample --sample 8
```

Status: Tested. Blender 5.3.1 Cycles CPU, 4 threads, Python 3.13, Windows 11.
