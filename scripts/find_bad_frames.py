#!/usr/bin/env python3
"""Find missing, empty, truncated, corrupt, wrong-sized, stale and suspiciously small frames.

    python find_bad_frames.py renders/shot010 --frames 1-240 --size 1920x1080

Exit code 0 when every expected frame passes, 1 when any needs re-rendering,
2 for usage errors. The printed re-render range feeds render_sequence.py.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import framecheck  # noqa: E402
import renderlib  # noqa: E402

BLOCKING = ("missing", "empty", "truncated", "corrupt", "wrong_size", "stale")


def discover(folder: Path, pattern: str, extension: str | None) -> tuple[dict[int, Path], str]:
    """Map frame numbers to files matching the pattern, and pick the extension."""
    renderlib.frame_name(pattern, 0)  # rejects a pattern without #
    last = list(re.finditer(r"#+", pattern))[-1]
    head, tail = pattern[:last.start()], pattern[last.end():]
    matcher = re.compile(re.escape(head) + r"(-?\d+)" + re.escape(tail) + r"(\.[A-Za-z0-9]+)$")
    found: dict[str, dict[int, Path]] = {}
    for path in sorted(folder.iterdir()):
        match = matcher.match(path.name) if path.is_file() else None
        if match:
            found.setdefault(match.group(2).lower(), {})[int(match.group(1))] = path
    if extension:
        extension = "." + extension.lower().lstrip(".")
    elif found:
        extension = max(found, key=lambda key: len(found[key]))
        if len(found) > 1:
            print(f"note: several file types present; checking {extension} (use --ext to choose)", file=sys.stderr)
    return found.get(extension or "", {}), extension or ""


def inspect(folder: Path, frames: list[int] | None, pattern: str = "frame_####", extension: str | None = None,
            size: tuple[int, int] | None = None, newer_than: Path | None = None,
            small_ratio: float = 0.3) -> dict:
    files, extension = discover(folder, pattern, extension)
    if frames is None:
        if not files:
            raise ValueError("no frames found; pass --frames to say what should exist")
        frames = list(range(min(files), max(files) + 1))
    reference = newer_than.stat().st_mtime if newer_than else None
    problems: list[dict] = []
    sizes: dict[int, int] = {}
    unverified = 0
    for frame in frames:
        path = files.get(frame)
        if path is None:
            problems.append({"frame": frame, "status": "missing", "detail": ""})
            continue
        result = framecheck.check_file(path)
        status, detail = result.status, result.detail
        if status == "unverified":
            unverified += 1
            status = "ok"
        if status == "ok" and size and result.width and (result.width, result.height) != size:
            status, detail = "wrong_size", f"{result.width}x{result.height}"
        if status == "ok" and reference and path.stat().st_mtime < reference:
            status, detail = "stale", f"older than {newer_than.name}"
        if status == "ok":
            sizes[frame] = path.stat().st_size
        else:
            problems.append({"frame": frame, "status": status, "detail": detail, "file": path.name})
    suspects = []
    if len(sizes) >= 5 and small_ratio > 0:
        median = sorted(sizes.values())[len(sizes) // 2]
        suspects = [{"frame": f, "bytes": b, "median_bytes": median}
                    for f, b in sizes.items() if b < median * small_ratio]
    redo = sorted(p["frame"] for p in problems if p["status"] in BLOCKING)
    return {
        "folder": folder.name, "extension": extension, "expected": len(frames),
        "good": len(sizes), "problems": problems, "suspects": suspects,
        "unverified": unverified, "rerender": renderlib.format_frames(redo),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check a rendered frame sequence before it is encoded.")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--frames", help="expected frames, for example 1-240; default: first to last found")
    parser.add_argument("--name", default="frame_####", help="file name pattern without extension")
    parser.add_argument("--ext", help="png, exr or jpg; default: the commonest in the folder")
    parser.add_argument("--size", help="expected WIDTHxHEIGHT")
    parser.add_argument("--newer-than", type=Path, help="flag frames older than this file, such as the .blend")
    parser.add_argument("--small-ratio", type=float, default=0.3,
                        help="report frames smaller than this fraction of the median size; 0 disables")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)
    if not args.folder.is_dir():
        parser.error(f"{args.folder} is not a folder")
    try:
        frames = renderlib.parse_frames(args.frames) if args.frames else None
        size = None
        if args.size:
            width, height = args.size.lower().split("x")
            size = (int(width), int(height))
        report = inspect(args.folder, frames, args.name, args.ext, size, args.newer_than, args.small_ratio)
    except (ValueError, OSError) as problem:
        parser.error(str(problem))
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for item in report["problems"]:
            print(f"{item['status']:<10} frame {item['frame']} {item['detail']}".rstrip())
        for item in report["suspects"]:
            print(f"suspect    frame {item['frame']} is {item['bytes']} bytes; median {item['median_bytes']}")
        print(f"{report['good']} of {report['expected']} frames good, {len(report['problems'])} to re-render, "
              f"{len(report['suspects'])} to look at, {report['unverified']} not structurally verifiable")
        if report["rerender"]:
            print(f"re-render: --frames {report['rerender']}")
    return 1 if report["problems"] else 0


if __name__ == "__main__":
    sys.exit(main())
