#!/usr/bin/env python3
"""Score the images from measure_tradeoffs.py against its reference and plot time against quality.

    python examples/advanced/score_tradeoffs.py out/tradeoffs --chart out/tradeoffs.png

SSIM is computed by FFmpeg. Reduced-resolution renders are first scaled back to
the reference size with Lanczos, which is what delivery would do. Needs FFmpeg;
--chart needs matplotlib.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import encode_benchmark  # noqa: E402


def score(ffmpeg: str, image: Path, reference: Path, width: int, height: int) -> float:
    graph = (f"[0:v]scale={width}:{height}:flags=lanczos,format=gbrp[a];[1:v]format=gbrp[b];[a][b]ssim")
    return encode_benchmark.parse_ssim(encode_benchmark.run(
        [ffmpeg, "-hide_banner", "-nostdin", "-i", str(image), "-i", str(reference), "-lavfi", graph,
         "-f", "null", "-"]))


def chart(rows: list[dict], path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    groups = [("fixed samples, raw", lambda n: n.startswith("spp") and n.endswith("_raw"), "o"),
              ("fixed samples, denoised", lambda n: n.startswith("spp") and n.endswith("_dn"), "s"),
              ("noise threshold, denoised", lambda n: n.startswith("thr"), "^"),
              ("reduced resolution, upscaled", lambda n: n.startswith("res") and not n.startswith("res100"), "D")]
    figure, axis = plt.subplots(figsize=(9, 5), dpi=100)
    for label, match, marker in groups:
        chosen = sorted((r for r in rows if match(r["name"])), key=lambda r: r["seconds"])
        axis.plot([r["seconds"] for r in chosen], [-10 * math.log10(1 - r["ssim"]) for r in chosen],
                  marker=marker, linestyle="none" if label.startswith("reduced") else "-", label=label)
        for r in chosen:
            short = r["name"].replace("_raw", "").replace("_dn", "").replace("_spp", "% / ").replace("res", "")
            axis.annotate(short, (r["seconds"], -10 * math.log10(1 - r["ssim"])), fontsize=7,
                          xytext=(3, 3), textcoords="offset points")
    axis.set_xscale("log")
    axis.set_xlabel("seconds per frame (log scale)")
    axis.set_ylabel("SSIM against reference, in dB: -10 log10(1 - SSIM)")
    axis.set_title("Test shot, one frame: what each extra second buys")
    axis.grid(True, which="both", alpha=0.3)
    axis.legend(fontsize=8)
    figure.tight_layout()
    figure.savefig(path)


def main() -> int:
    parser = argparse.ArgumentParser(description="Score trade-off renders against the reference.")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--chart", type=Path)
    parser.add_argument("--ffmpeg", default=os.environ.get("FFMPEG", "ffmpeg"))
    args = parser.parse_args()
    ffmpeg = shutil.which(args.ffmpeg)
    if not ffmpeg:
        parser.error("FFmpeg not found")
    data = json.loads((args.folder / "results.json").read_text(encoding="utf-8"))
    rows = [r for r in data["rows"] if r["name"] != "reference"]
    reference = args.folder / "reference.png"
    full = next(r for r in data["rows"] if r["name"] == "reference")
    header = reference.read_bytes()[16:24]
    width, height = int.from_bytes(header[:4], "big"), int.from_bytes(header[4:], "big")
    for row in rows:
        row["ssim"] = score(ffmpeg, args.folder / f"{row['name']}.png", reference, width, height)
    print(f"reference: {full['samples']} samples, {full['seconds']} s")
    print("| Variant | Seconds | SSIM |")
    print("|---|---:|---:|")
    for row in rows:
        print(f"| {row['name']} | {row['seconds']:.2f} | {row['ssim']:.4f} |")
    print("persistent data:", json.dumps(data["persistent"]))
    data["rows"] = [full] + rows
    (args.folder / "scored.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    if args.chart:
        chart(rows, args.chart)
    return 0


if __name__ == "__main__":
    sys.exit(main())
