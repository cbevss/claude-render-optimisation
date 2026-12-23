#!/usr/bin/env python3
"""Start a chunked render, hard-kill Blender part way, and let the supervisor resume it.

    python examples/intermediate/kill_and_resume.py --blend out/demo.blend --output out/resumed

Only the Blender process that this script's own supervisor launched is killed:
its id is read from the pid file that render_sequence.py writes.
"""
from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import renderlib  # noqa: E402


def frame_records(log: Path) -> list[dict]:
    return [r for r in renderlib.read_log(log) if r.get("event") == "frame"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Demonstrate resume after a hard kill.")
    parser.add_argument("--blend", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--frames", default="1-48")
    parser.add_argument("--chunk-size", type=int, default=16)
    parser.add_argument("--kill-after", type=int, default=21, help="kill once this many frames are logged")
    parser.add_argument("--blender", default=os.environ.get("BLENDER", "blender"))
    parser.add_argument("--threads", type=int, default=0)
    args = parser.parse_args()
    if args.output.exists() and any(args.output.glob("*.png")):
        parser.error("--output must be empty so that the run starts from nothing")
    log = args.output / "render_log.jsonl"
    started = time.monotonic()
    supervisor = subprocess.Popen(
        [sys.executable, str(SCRIPTS / "run_chunks.py"), "--blend", str(args.blend), "--output", str(args.output),
         "--frames", args.frames, "--chunk-size", str(args.chunk_size), "--blender", args.blender,
         "--threads", str(args.threads)])
    killed = None
    while supervisor.poll() is None and killed is None:
        time.sleep(0.2)
        records = frame_records(log)
        pids = list(args.output.glob(".chunk*.pid"))
        if len(records) >= args.kill_after and pids:
            try:
                target = int(pids[0].read_text(encoding="utf-8"))
                os.kill(target, signal.SIGTERM)  # on Windows this is TerminateProcess
                killed = {"after_frames": len(records), "last_frame": records[-1]["frame"],
                          "at_seconds": round(time.monotonic() - started, 1)}
            except (OSError, ValueError):
                pass
    code = supervisor.wait()
    records = renderlib.read_log(log)
    frames = [r["frame"] for r in records if r.get("event") == "frame"]
    summary = {
        "killed": killed, "exit_code": code, "wall_seconds": round(time.monotonic() - started, 1),
        "frame_records": len(frames), "distinct_frames": len(set(frames)),
        "rendered_twice": sorted({f for f in frames if frames.count(f) > 1}),
        "launches": [{k: r[k] for k in ("chunk", "attempt", "exit_code", "wall_seconds", "frames")}
                     for r in records if r.get("event") == "launch"],
    }
    print(json.dumps(summary, indent=2))
    return code if killed else 1


if __name__ == "__main__":
    sys.exit(main())
