#!/usr/bin/env python3
"""Fill in the render budget worksheet: does the job fit, and what may a frame cost?

    python budget.py templates/budget.json
    python budget.py my-job.json --markdown > budget.md
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import renderlib  # noqa: E402


def compute(job: dict) -> dict:
    """Machine seconds needed per shot against machine seconds available.

    available = deadline days x hours per day x 3600 x machines x (1 - reserve)
    needed    = frames x seconds per frame x full renders + encode
    """
    for key in ("days_until_delivery", "render_hours_per_day", "machines", "shots"):
        if key not in job:
            raise ValueError(f"budget file lacks {key!r}")
    reserve = float(job.get("reserve_fraction", 0.3))
    if not 0 <= reserve < 1:
        raise ValueError("reserve_fraction must be from 0 up to but not including 1")
    days, hours, machines = (float(job["days_until_delivery"]), float(job["render_hours_per_day"]),
                             int(job["machines"]))
    if days <= 0 or not 0 < hours <= 24 or machines < 1:
        raise ValueError("days and hours must be positive (hours at most 24) and machines at least 1")
    available = days * hours * 3600 * machines * (1 - reserve)
    shots = []
    for shot in job["shots"]:
        frames = int(shot["frames"])
        cost = float(shot["seconds_per_frame"])
        renders = float(shot.get("full_renders", 2))
        if frames < 1 or cost <= 0 or renders <= 0:
            raise ValueError(f"shot {shot.get('name')!r}: frames, seconds_per_frame and full_renders must be positive")
        shots.append({
            "name": str(shot["name"]), "frames": frames, "seconds_per_frame": cost, "full_renders": renders,
            "encode_seconds": float(shot.get("encode_seconds", 0)),
            "needed_seconds": frames * cost * renders + float(shot.get("encode_seconds", 0)) * renders,
            "measured": bool(shot.get("measured", False)),
        })
    if not shots:
        raise ValueError("budget file lists no shots")
    needed = sum(s["needed_seconds"] for s in shots)
    encode = sum(s["encode_seconds"] * s["full_renders"] for s in shots)
    scale = max(available - encode, 0) / (needed - encode)
    for shot in shots:
        shot["share"] = shot["needed_seconds"] / needed
        shot["max_seconds_per_frame"] = shot["seconds_per_frame"] * scale
    return {
        "job": job.get("job", ""), "available_seconds": available, "needed_seconds": needed,
        "fits": needed <= available, "utilisation": needed / available, "cost_scale_to_fit": scale,
        "reserve_fraction": reserve, "shots": shots,
        "unmeasured": [s["name"] for s in shots if not s["measured"]],
    }


def table(report: dict) -> str:
    t = renderlib.human_time
    lines = ["| Shot | Frames | s/frame | Full renders | Machine time | Share | Ceiling s/frame |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for s in report["shots"]:
        lines.append(f"| {s['name']}{'' if s['measured'] else ' *'} | {s['frames']} | {s['seconds_per_frame']:g} | "
                     f"{s['full_renders']:g} | {t(s['needed_seconds'])} | {s['share']:.0%} | "
                     f"{s['max_seconds_per_frame']:.1f} |")
    lines.append("")
    lines.append(f"Needed {t(report['needed_seconds'])} of {t(report['available_seconds'])} usable "
                 f"({report['utilisation']:.0%}, after a {report['reserve_fraction']:.0%} reserve): "
                 f"{'fits' if report['fits'] else 'DOES NOT FIT'}.")
    if report["unmeasured"]:
        lines.append("* seconds per frame is a guess, not a measured sample.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render budget worksheet. Exit 1 when the job does not fit.")
    parser.add_argument("job", type=Path, help="JSON file; see templates/budget.json")
    parser.add_argument("--markdown", "--table", action="store_true", help="print the table (default)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = compute(json.loads(args.job.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError) as problem:
        parser.error(f"{args.job.name}: {problem}")
    print(json.dumps(report, indent=2) if args.json else table(report))
    return 0 if report["fits"] else 1


if __name__ == "__main__":
    sys.exit(main())
