"""Time one frame under controlled changes, inside Blender, and save the images.

    blender -b out/demo.blend -t 4 --python-exit-code 1 \
        --python examples/advanced/measure_tradeoffs.py -- --output out/tradeoffs

Writes results.json plus one PNG per variant for score_tradeoffs.py.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import bpy


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--frame", type=int, default=36)
    parser.add_argument("--reference-samples", type=int, default=1024)
    parser.add_argument("--repeats", type=int, default=3, help="timings per variant; the fastest is kept")
    parser.add_argument("--reference-only", action="store_true",
                        help="re-render just the reference, for example with more samples")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:])
    args.output.mkdir(parents=True, exist_ok=True)
    scene = bpy.context.scene
    render, cycles = scene.render, scene.cycles
    stats: list[tuple[float, str]] = []
    bpy.app.handlers.render_stats.append(lambda *a: stats.append((time.perf_counter(), str(a[0]))))

    def one(name, repeats=None, **settings):
        runs = [timed(name, **settings) for _ in range(repeats or args.repeats)]
        return min(runs, key=lambda r: r["seconds"])

    def timed(name, *, samples=48, threshold=0.0, denoise=True, percent=100, frame=None, save=True, bounces=12):
        scene.frame_set(frame or args.frame)
        cycles.samples = samples
        cycles.use_adaptive_sampling = threshold > 0
        if threshold > 0:
            cycles.adaptive_threshold = threshold
        cycles.use_denoising = denoise
        cycles.max_bounces = bounces
        cycles.transmission_bounces = bounces
        cycles.glossy_bounces = min(bounces, 4)
        render.resolution_percentage = percent
        render.filepath = str(args.output.resolve() / f"{name}.png")
        stats.clear()
        start = time.perf_counter()
        bpy.ops.render.render(write_still=save)
        seconds = time.perf_counter() - start
        sampling = next((t for t, m in stats if "Sample " in m), start)
        finished = next((t for t, m in stats if "Finished" in m), start + seconds)
        return {"name": name, "seconds": round(seconds, 3), "before_sampling": round(sampling - start, 3),
                "sampling_and_denoise": round(finished - sampling, 3),
                "after": round(start + seconds - finished, 3), "percent": percent,
                "samples": samples, "threshold": threshold, "denoise": denoise, "bounces": bounces}

    render.use_persistent_data = True
    if args.reference_only:
        path = args.output / "results.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        one("warmup", repeats=1, samples=8, save=False)
        fresh = one("reference", repeats=1, samples=args.reference_samples, denoise=False)
        data["rows"] = [fresh if r["name"] == "reference" else r for r in data["rows"]]
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print("MEASURED reference only")
        return
    rows = []
    one("warmup", repeats=1, samples=8, save=False)
    rows.append(one("reference", repeats=1, samples=args.reference_samples, denoise=False))
    for samples in (16, 32, 64, 128):
        rows.append(one(f"spp{samples}_raw", samples=samples, denoise=False))
        rows.append(one(f"spp{samples}_dn", samples=samples))
    for threshold in (0.1, 0.05, 0.02, 0.01):
        rows.append(one(f"thr{threshold}", samples=512, threshold=threshold))
    for percent, samples in ((100, 32), (75, 32), (67, 32), (50, 32), (67, 72), (50, 128)):
        rows.append(one(f"res{percent}_spp{samples}", samples=samples, percent=percent))
    for bounces in (12, 6, 3):
        rows.append(one(f"bounces{bounces}", samples=64, bounces=bounces))

    persistent = {}
    for label, value in (("off", False), ("on", True), ("off_again", False), ("on_again", True)):
        render.use_persistent_data = value
        one("prime", repeats=1, samples=16, save=False, frame=1)
        persistent[label] = [one(f"persist_{label}", repeats=1, samples=16, save=False, frame=f)
                             for f in range(2, 8)]

    result = {"blender": bpy.app.version_string, "frame": args.frame, "repeats": args.repeats, "rows": rows,
              "persistent": {k: {"seconds_per_frame": round(sum(r["seconds"] for r in v) / len(v), 3),
                                 "before_sampling": round(sum(r["before_sampling"] for r in v) / len(v), 4)}
                             for k, v in persistent.items()}}
    (args.output / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("MEASURED", len(rows))


if __name__ == "__main__":
    main()
