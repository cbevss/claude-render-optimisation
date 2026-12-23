#!/usr/bin/env python3
"""Supervise a chunked render: one Blender process per chunk, verify, retry, kill stalls.

    python run_chunks.py --blend shot.blend --plan plan.json --output renders/shot010

Extra settings for render_sequence.py go after "--", for example:  -- --samples 256
A crashed or killed chunk is relaunched and renders only the frames still missing.
Ctrl+C stops the Blender processes this script started; rerun to continue.
Exit code 0 when every planned frame verifies, 1 otherwise, 130 when interrupted.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import find_bad_frames  # noqa: E402
import renderlib  # noqa: E402

RENDERER = Path(__file__).resolve().parent / "render_sequence.py"
MANIFEST = "render_manifest.json"
REFUSAL = "refusing to resume"
STOP = threading.Event()


def blender_command(executable: str) -> list[str]:
    """A .py value is treated as a wrapper script that forwards its arguments to Blender."""
    return [sys.executable, executable] if executable.lower().endswith(".py") else [executable]


def remaining(output: Path, frames: str, name: str) -> str:
    if not output.is_dir():
        return frames
    return find_bad_frames.inspect(output, renderlib.parse_frames(frames), name, small_ratio=0)["rerender"]


def blend_changed(output: Path, blend: Path) -> bool:
    """True when the frames in `output` were started from another save of the file.

    render_sequence.py checks this too, but it is never launched when every
    frame is already on disk, and old frames would then pass as finished.
    """
    try:
        recorded = json.loads((output / MANIFEST).read_text(encoding="utf-8")).get("blend")
    except (OSError, ValueError):
        return False
    stat = blend.stat()
    return recorded is not None and recorded != [blend.name, stat.st_size, int(stat.st_mtime)]


def reason(console: Path, start: int) -> str:
    """The most telling line a failed launch wrote to its console file."""
    with console.open("rb") as handle:
        handle.seek(start)
        lines = [x.strip() for x in handle.read().decode("utf-8", "replace").splitlines()
                 if x.strip() and "WARNING" not in x]
    for word in (REFUSAL, "failed verification", "Error", "error"):
        for line in reversed(lines):
            if word in line:
                return line
    return lines[-1] if lines else ""


def terminate(process: subprocess.Popen, pid_file: Path) -> None:
    """End Blender by the id it wrote (the direct child may be a wrapper), else the child."""
    try:
        os.kill(int(pid_file.read_text(encoding="utf-8")), signal.SIGTERM)
    except (OSError, ValueError):
        process.kill()


def run_once(command: list[str], pid_file: Path, console: Path, stall: float,
             start_timeout: float = 0.0) -> tuple[int, bool]:
    """Run one Blender process; kill it when it stops making progress.

    The renderer rewrites its pid file after every frame, so each process is
    judged by its own progress and not by that of its neighbours.
    """
    pid_file.unlink(missing_ok=True)
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    stalled = False
    with console.open("ab") as sink:
        process = subprocess.Popen(command, stdout=sink, stderr=subprocess.STDOUT,
                                   stdin=subprocess.DEVNULL, creationflags=flags)
        progress, stamp = time.monotonic(), None
        while process.poll() is None:
            time.sleep(0.5)
            if STOP.is_set():
                terminate(process, pid_file)
                process.wait()
                break
            try:
                latest = pid_file.stat().st_mtime_ns
            except OSError:
                latest = None
            if latest != stamp:
                progress, stamp = time.monotonic(), latest
            limit = stall if latest is not None else start_timeout
            if limit and time.monotonic() - progress > limit:
                if stalled:
                    process.kill()  # the polite signal was ignored
                else:
                    terminate(process, pid_file)
                stalled, progress = True, time.monotonic()
    pid_file.unlink(missing_ok=True)
    return process.returncode, stalled


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    extra: list[str] = []
    if "--" in argv:
        split = argv.index("--")
        argv, extra = argv[:split], argv[split + 1:]
    parser = argparse.ArgumentParser(description="Run a chunk plan with retries.",
                                     epilog="Arguments after -- are passed to render_sequence.py.")
    parser.add_argument("--blend", type=Path, required=True)
    parser.add_argument("--plan", type=Path, help="plan.json from plan_chunks.py")
    parser.add_argument("--only-worker", type=int, metavar="N",
                        help="with --plan: only the chunks assigned to worker N, for splitting a plan over machines")
    parser.add_argument("--frames", help="without --plan: the frames to render")
    parser.add_argument("--chunk-size", type=int, default=24, help="without --plan: frames per launch")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--name", default="frame_####")
    parser.add_argument("--blender", default=os.environ.get("BLENDER", "blender"),
                        help="Blender executable or a .py wrapper; default: $BLENDER, else blender on PATH")
    parser.add_argument("--threads", type=int, default=0, help="Blender threads per process; 0 = all")
    parser.add_argument("--workers", type=int, default=1, help="simultaneous Blender processes on this machine")
    parser.add_argument("--retries", type=int, default=2, help="relaunches per chunk after a failure")
    parser.add_argument("--stall-seconds", type=float, default=0.0,
                        help="kill a process that finishes no frame for this long; set to several frame times")
    parser.add_argument("--start-timeout", type=float, default=0.0,
                        help="kill a process that has not loaded the file after this long; 0 = never")
    args = parser.parse_args(argv)
    if not args.blend.is_file():
        parser.error(f"no blend file at {args.blend}")
    if bool(args.plan) == bool(args.frames):
        parser.error("give exactly one of --plan or --frames")
    if args.only_worker is not None and not args.plan:
        parser.error("--only-worker needs --plan")
    if not shutil.which(args.blender) and not Path(args.blender).is_file():
        parser.error(f"Blender not found at {args.blender!r}; pass --blender or set BLENDER")
    if args.chunk_size < 1 or args.workers < 1 or args.retries < 0:
        parser.error("--chunk-size and --workers must be at least 1, --retries at least 0")
    try:
        if args.plan:
            listed = json.loads(args.plan.read_text(encoding="utf-8"))["chunks"]
            chunks = [c["frames"] for c in listed if args.only_worker is None or c["worker"] == args.only_worker]
            if listed and not chunks:
                parser.error(f"the plan assigns nothing to worker {args.only_worker}")
        else:
            frames = renderlib.parse_frames(args.frames)
            chunks = [renderlib.format_frames(frames[i:i + args.chunk_size])
                      for i in range(0, len(frames), args.chunk_size)]
    except (OSError, ValueError, KeyError) as problem:
        parser.error(f"cannot read the frame list: {problem}")

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if blend_changed(output, args.blend) and "--accept-settings-change" not in extra:
        print(f"{REFUSAL}: {args.blend.name} was saved again after these frames were started. Render to a new "
              "folder, or add  -- --accept-settings-change  if the edit cannot alter pixels.", file=sys.stderr)
        return 1
    log = output / "render_log.jsonl"
    lock = threading.Lock()
    launches: list[int] = []
    STOP.clear()

    def event(record: dict) -> None:
        with lock, log.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record) + "\n")

    def run_chunk(item: tuple[int, str]) -> bool:
        number, spec = item
        for attempt in range(args.retries + 1):
            if STOP.is_set():
                return False
            todo = remaining(output, spec, args.name)
            if not todo:
                return True
            pid_file = output / f".chunk{number}.pid"
            command = blender_command(args.blender) + [
                "-b", str(args.blend.resolve()), "-t", str(args.threads), "--python-exit-code", "1",
                "--python", str(RENDERER), "--", "--output", str(output), "--name", args.name,
                "--frames", todo, "--log", str(log), "--pid-file", str(pid_file), *extra]
            print(f"chunk {number} attempt {attempt + 1}: frames {todo}", flush=True)
            launches.append(number)
            console = output / f"chunk{number:03d}.console.txt"
            start = console.stat().st_size if console.is_file() else 0
            began = time.monotonic()
            code, stalled = run_once(command, pid_file, console, args.stall_seconds, args.start_timeout)
            wall = time.monotonic() - began
            event({"event": "launch", "chunk": number, "attempt": attempt + 1, "exit_code": code,
                   "stalled": stalled, "wall_seconds": round(wall, 3), "frames": todo})
            left = remaining(output, spec, args.name)
            print(f"chunk {number} exit {code}{' (stalled, killed)' if stalled else ''} after "
                  f"{renderlib.human_time(wall)}; remaining: {left or 'none'}", flush=True)
            if not left:
                return True
            why = reason(console, start)
            print(f"chunk {number}: {why}", flush=True)
            if REFUSAL in why:
                return False  # a retry would be refused again
        return False

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        jobs = [pool.submit(run_chunk, item) for item in enumerate(chunks)]
        try:
            while not all(job.done() for job in jobs):
                time.sleep(0.2)
        except KeyboardInterrupt:
            print("stopping; finished frames are kept", flush=True)
            STOP.set()
    if STOP.is_set():
        return 130
    results = [job.result() for job in jobs]
    failed = [chunks[i] for i, ok in enumerate(results) if not ok]
    if failed:
        print(f"FAILED chunks: {'; '.join(failed)}. See the chunk console files in {output.name}.")
        return 1
    print(f"all {len(chunks)} chunk(s) verified")
    if chunks and not launches:
        print("nothing was launched: every frame was already valid, so overrides after -- were not compared")
    return 0


if __name__ == "__main__":
    sys.exit(main())
