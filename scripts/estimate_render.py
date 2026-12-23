#!/usr/bin/env python3
"""Estimate a whole render from the timing log of a few sampled frames.

    python estimate_render.py --log renders/sample/render_log.jsonl --frames 1-720

Sample first (render_sequence.py --sample 8), then run this before committing
the machine. Exit code 1 when --deadline is given and the estimate misses it.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import renderlib  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Estimate total render time from sampled frames.")
    parser.add_argument("--log", type=Path, help="timing log written by render_sequence.py")
    parser.add_argument("--times", help="measured frames by hand instead, as frame:seconds pairs, e.g. 1:41,60:55")
    parser.add_argument("--frames", required=True, help="the full range to be rendered, e.g. 1-720")
    parser.add_argument("--launches", type=int, default=1, help="number of Blender launches (chunks)")
    parser.add_argument("--launch-overhead", type=float, default=0.0,
                        help="seconds per launch spent outside frames: start-up and file load")
    parser.add_argument("--workers", type=int, default=1, help="identical machines rendering in parallel")
    parser.add_argument("--safety", type=float, default=1.15, help="multiplier on the upper bound (default 1.15)")
    parser.add_argument("--deadline", type=float, metavar="HOURS", help="wall-clock hours available")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if bool(args.log) == bool(args.times):
        parser.error("give exactly one of --log or --times")
    try:
        frames = renderlib.parse_frames(args.frames)
        if args.log:
            if not args.log.is_file():
                parser.error(f"no log at {args.log}")
            warm, cold = renderlib.frame_times(renderlib.read_log(args.log))
        else:
            pairs = (item.split(":") for item in args.times.split(","))
            warm, cold = {int(f): float(s) for f, s in pairs}, []
        report = renderlib.estimate(frames, warm, cold, launches=args.launches,
                                    launch_overhead=args.launch_overhead, workers=args.workers,
                                    safety=args.safety)
    except ValueError as problem:
        parser.error(str(problem))
    fits = None
    if args.deadline is not None:
        fits = report["wall_clock_seconds"] <= args.deadline * 3600
        report["deadline_seconds"] = args.deadline * 3600
        report["fits_deadline"] = fits
        report["required_seconds_per_frame"] = (
            args.deadline * 3600 * args.workers / args.safety - report["overhead_seconds"]) / len(frames)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        t = renderlib.human_time
        half = report["interval_95_half_width_seconds"]
        print(f"frames             {report['frames']}  from {report['samples_used']} warm samples")
        print(f"seconds per frame  mean {report['seconds_per_frame_mean']:.2f}  "
              f"range {report['seconds_per_frame_min']:.2f} to {report['seconds_per_frame_max']:.2f}")
        print(f"render             {t(report['render_seconds'])}"
              + (f"  (95 % sampling interval +/- {t(half)})" if half is not None else ""))
        print(f"overhead           {t(report['overhead_seconds'])} over {args.launches} launch(es)")
        print(f"plan for           {t(report['wall_clock_seconds'])} wall clock on {args.workers} worker(s), "
              f"upper bound x {args.safety}")
        if fits is not None:
            print(f"deadline           {'fits' if fits else 'DOES NOT FIT'} {args.deadline} h; budget is "
                  f"{report['required_seconds_per_frame']:.2f} s per frame")
        for warning in report["warnings"]:
            print(f"warning: {warning}")
    return 1 if fits is False else 0


if __name__ == "__main__":
    sys.exit(main())
