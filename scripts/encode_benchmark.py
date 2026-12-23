#!/usr/bin/env python3
"""Measure encode speed, size and SSIM for FFmpeg encoder presets on your own footage.

    python encode_benchmark.py --input "renders/shot010/frame_%04d.png" --fps 24 \
        --case libx264:medium:18 --case libx264:veryfast:18 --json bench.json

Each case is encoder:preset:crf. Results hold for this input, this machine and
this thread count only; rerun on a representative few seconds of your material.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

DEFAULT_CASES = [
    "libx264:ultrafast:18", "libx264:veryfast:18", "libx264:medium:18", "libx264:slow:18",
    "libx265:ultrafast:20", "libx265:medium:20", "libsvtav1:10:30", "libsvtav1:6:30",
]


def parse_case(text: str) -> tuple[str, str, int]:
    parts = text.split(":")
    if len(parts) != 3 or not parts[0] or not parts[1]:
        raise ValueError(f"case {text!r} must be encoder:preset:crf")
    return parts[0], parts[1], int(parts[2])


def parse_ssim(log: str) -> float:
    found = re.findall(r"SSIM .*All:([0-9.]+)", log)
    if not found:
        raise ValueError("no SSIM line in FFmpeg output")
    return float(found[-1])


def first_number(source: str) -> int:
    """Lowest frame number on disk: FFmpeg itself only looks for a start between 0 and 4."""
    folder, name = os.path.split(source)
    found = re.search(r"%0?\d*d", name)
    if not found:
        raise ValueError("an image pattern needs a number such as %04d")
    matcher = re.compile(re.escape(name[:found.start()]) + r"(\d+)" + re.escape(name[found.end():]))
    try:
        numbers = [int(m.group(1)) for m in map(matcher.fullmatch, os.listdir(folder or ".")) if m]
    except OSError as problem:
        raise ValueError(f"cannot list the image folder: {problem}") from problem
    if not numbers:
        raise ValueError(f"no files match {name}")
    return min(numbers)


def input_args(source: str, fps: float) -> list[str]:
    if "%" not in source:
        return ["-i", source]
    return ["-framerate", f"{fps:g}", "-start_number", str(first_number(source)), "-i", source]


def run(command: list[str]) -> str:
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          stdin=subprocess.DEVNULL, creationflags=flags)
    if done.returncode:
        raise RuntimeError((done.stderr.strip().splitlines() or ["FFmpeg failed"])[-1])
    return done.stderr


def benchmark(ffmpeg: str, source: str, fps: float, cases: list[tuple[str, str, int]],
              threads: int, repeats: int) -> list[dict]:
    rows = []
    base = [ffmpeg, "-hide_banner", "-nostdin", "-y"]
    with tempfile.TemporaryDirectory() as scratch:
        for encoder, preset, crf in cases:
            out = Path(scratch) / "case.mp4"
            times = []
            for _ in range(repeats):
                command = base + input_args(source, fps) + [
                    "-an", "-vf", "format=yuv420p", "-c:v", encoder, "-preset", preset, "-crf", str(crf)]
                if threads:
                    command += ["-threads", str(threads)]
                start = time.perf_counter()
                run(command + [str(out)])
                times.append(time.perf_counter() - start)
            log = run([ffmpeg, "-hide_banner", "-nostdin", "-i", str(out)] + input_args(source, fps) + [
                "-lavfi", "[0:v]settb=AVTB,setpts=N[a];[1:v]format=yuv420p,settb=AVTB,setpts=N[b];[a][b]ssim",
                "-f", "null", "-"])
            rows.append({"encoder": encoder, "preset": preset, "crf": crf, "seconds": round(min(times), 3),
                         "bytes": out.stat().st_size, "ssim": parse_ssim(log)})
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark FFmpeg presets: time, size and SSIM.")
    parser.add_argument("--input", required=True, help="video file or image pattern such as frame_%%04d.png")
    parser.add_argument("--fps", type=float, default=24.0, help="frame rate for image patterns")
    parser.add_argument("--case", action="append", help="encoder:preset:crf; repeatable")
    parser.add_argument("--threads", type=int, default=0, help="encoder threads; 0 leaves FFmpeg's choice")
    parser.add_argument("--repeats", type=int, default=2, help="timing repeats; the fastest is reported")
    parser.add_argument("--ffmpeg", default=os.environ.get("FFMPEG", "ffmpeg"))
    parser.add_argument("--json", type=Path, help="also write results to this file")
    args = parser.parse_args(argv)
    ffmpeg = shutil.which(args.ffmpeg)
    if not ffmpeg:
        parser.error("FFmpeg not found; put it on PATH, set FFMPEG or pass --ffmpeg")
    try:
        cases = [parse_case(c) for c in (args.case or DEFAULT_CASES)]
        rows = benchmark(ffmpeg, args.input, args.fps, cases, args.threads, max(args.repeats, 1))
    except (ValueError, RuntimeError) as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 1
    print("| Encoder | Preset | CRF | Seconds | KiB | SSIM |")
    print("|---|---|---:|---:|---:|---:|")
    for r in rows:
        print(f"| {r['encoder']} | {r['preset']} | {r['crf']} | {r['seconds']:.2f} | "
              f"{r['bytes'] / 1024:.0f} | {r['ssim']:.4f} |")
    if args.json:
        args.json.write_text(json.dumps({"threads": args.threads, "results": rows}, indent=2) + "\n",
                             encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
