#!/usr/bin/env python3
"""Plot sampled frame times against the full render they predicted.

    python examples/basic/plot_estimate.py --out out/estimate.png

Uses the two logs committed beside this script, which came from a real run.
Needs matplotlib.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "scripts"))
import renderlib  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Plot estimate against actual.")
    parser.add_argument("--sample", type=Path, default=HERE / "sample_log.jsonl")
    parser.add_argument("--full", type=Path, default=HERE / "full_log.jsonl")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    warm, cold = renderlib.frame_times(renderlib.read_log(args.sample))
    records = [r for r in renderlib.read_log(args.full) if r.get("event") == "frame"]
    frames = [r["frame"] for r in records]
    actual = [r["seconds"] for r in records]
    report = renderlib.estimate(frames, warm, cold, safety=1.15)
    figure, (top, bottom) = plt.subplots(2, 1, figsize=(9, 6), dpi=100, height_ratios=[3, 2])
    top.plot(frames, actual, label="full render, seconds per frame", color="0.35")
    top.plot(frames, [renderlib.interpolate_cost(f, warm) for f in frames], "--", label="interpolated from sample")
    top.plot(list(warm), list(warm.values()), "o", label=f"{len(warm)} sampled frames")
    top.set_xlabel("frame")
    top.set_ylabel("seconds")
    top.legend(fontsize=8)
    top.grid(alpha=0.3)
    half = report["interval_95_half_width_seconds"]
    names = ["estimate", "planning figure", "actual"]
    values = [report["render_seconds"], report["planning_seconds"], sum(actual)]
    bars = bottom.barh(names, values, color=["C1", "C0", "0.35"])
    bottom.errorbar(values[0], 0, xerr=half, color="black", capsize=4)
    for bar, value in zip(bars, values):
        bottom.text(5, bar.get_y() + bar.get_height() / 2, f"{value:.0f} s", va="center", color="white", fontsize=9)
    bottom.invert_yaxis()
    bottom.set_xlabel("total seconds for 48 frames (bar on the estimate: 95 % sampling interval)")
    figure.tight_layout()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(args.out)
    print(f"estimate {values[0]:.1f} s, planning {values[1]:.1f} s, actual {values[2]:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
