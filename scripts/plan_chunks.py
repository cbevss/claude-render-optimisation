#!/usr/bin/env python3
"""Split a frame range into chunks of similar predicted cost and assign them to workers.

    python plan_chunks.py --frames 1-720 --log renders/sample/render_log.jsonl \
        --launch-overhead 20 --workers 2 --out plan.json

With --done-dir, frames that already pass verification are left out, so the plan
covers only what remains.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import find_bad_frames  # noqa: E402
import renderlib  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Plan render chunks.")
    parser.add_argument("--frames", required=True, help="e.g. 1-720")
    parser.add_argument("--log", type=Path, help="timing log, so chunks are balanced by cost not by count")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--launch-overhead", type=float, default=0.0,
                        help="seconds per Blender launch outside frames, including the slow first frame")
    parser.add_argument("--max-overhead", type=float, default=0.05,
                        help="largest share of a chunk that may be launch overhead (default 0.05)")
    parser.add_argument("--max-chunk-seconds", type=float, default=1800.0)
    parser.add_argument("--chunks-per-worker", type=int, default=4)
    parser.add_argument("--done-dir", type=Path, help="skip frames already valid in this folder")
    parser.add_argument("--name", default="frame_####")
    parser.add_argument("--out", type=Path, help="write the plan here as JSON; default: stdout")
    args = parser.parse_args(argv)
    try:
        frames = renderlib.parse_frames(args.frames)
        if args.done_dir and args.done_dir.is_dir():
            report = find_bad_frames.inspect(args.done_dir, frames, args.name, small_ratio=0)
            frames = renderlib.parse_frames(report["rerender"]) if report["rerender"] else []
            if not frames:
                print("nothing left to render", file=sys.stderr)
                if args.out:
                    args.out.write_text(json.dumps({"frames": 0, "chunks": []}, indent=2) + "\n", encoding="utf-8")
                return 0
        costs = {}
        if args.log:
            costs, _ = renderlib.frame_times(renderlib.read_log(args.log))
            if not costs:
                parser.error(f"{args.log} holds no warm frame times")
        elif args.launch_overhead:
            parser.error("--launch-overhead is in seconds, so it needs --log for frame costs in seconds")
        plan = renderlib.plan_chunks(
            frames, costs, workers=args.workers, launch_overhead=args.launch_overhead,
            max_overhead=args.max_overhead, max_chunk_seconds=args.max_chunk_seconds,
            chunks_per_worker=args.chunks_per_worker)
    except ValueError as problem:
        parser.error(str(problem))
    text = json.dumps(plan, indent=2) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        print(f"{len(plan['chunks'])} chunks, predicted wall clock "
              f"{renderlib.human_time(plan['predicted_wall_seconds']) if costs else 'unknown (no timing log)'}")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
