"""Resumable, verified frame-by-frame rendering inside Blender, with a timing log.

    blender -b scene.blend -t 0 --python-exit-code 1 --python render_sequence.py -- \
        --output renders/shot010 --frames 1-240

Each frame is written to a scratch folder, checked for integrity and then moved
into place in one step, so a killed process never leaves a half frame behind a
final name. Run the same command again and only missing or damaged frames are
rendered. A manifest of the settings stops a resume from mixing two looks.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import framecheck  # noqa: E402
import renderlib  # noqa: E402

EXTENSIONS = {"PNG": ".png", "JPEG": ".jpg", "OPEN_EXR": ".exr", "OPEN_EXR_MULTILAYER": ".exr",
              "TIFF": ".tif", "WEBP": ".webp"}
MANIFEST = "render_manifest.json"


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="blender -b scene.blend --python render_sequence.py --",
        description="Render frames one at a time, skipping those already valid on disk.")
    parser.add_argument("--output", required=True, help="folder for the finished frames")
    parser.add_argument("--name", default="frame_####", help="file name pattern, # marks the number")
    parser.add_argument("--frames", help="for example 1-240 or 1-240x8; default: the scene range")
    parser.add_argument("--sample", type=int, metavar="N",
                        help="render only N frames spread over the range, to time them (use an empty folder)")
    parser.add_argument("--no-warmup", action="store_true",
                        help="with --sample, do not render an extra warm-up frame first")
    parser.add_argument("--log", help="JSON-lines timing log; default OUTPUT/render_log.jsonl")
    parser.add_argument("--scene", help="scene name; default: the file's active scene")
    parser.add_argument("--format", choices=["PNG", "JPEG", "OPEN_EXR"], help="override the file format")
    parser.add_argument("--samples", type=int, help="override Cycles max samples")
    parser.add_argument("--noise-threshold", type=float, help="override the adaptive sampling threshold")
    parser.add_argument("--resolution-percentage", type=int, help="override the resolution percentage")
    parser.add_argument("--denoise", choices=["on", "off"], help="override Cycles render denoising")
    parser.add_argument("--persistent-data", choices=["on", "off"], default="on",
                        help="keep scene data between frames (default on)")
    parser.add_argument("--force", action="store_true", help="render even frames that are already valid")
    parser.add_argument("--accept-settings-change", action="store_true",
                        help="resume although settings or the blend file differ from the manifest")
    parser.add_argument("--pid-file", help="write this process id here (used by run_chunks.py)")
    # Cycles reads these two from the same place on the command line; they are declared so as not to be refused.
    parser.add_argument("--cycles-device", help="handled by Cycles: CPU, OPTIX, CUDA, HIP, ONEAPI or METAL")
    parser.add_argument("--cycles-print-stats", action="store_true",
                        help="handled by Cycles: print memory and time statistics")
    args = parser.parse_args(argv)
    if args.sample is not None and args.sample < 1:
        parser.error("--sample must be at least 1")
    return args


def apply_overrides(scene, args) -> None:
    render = scene.render
    if args.format:
        image = render.image_settings
        if hasattr(image, "media_type"):  # Blender 5.0 and later
            image.media_type = "IMAGE"
        image.file_format = args.format
    if args.resolution_percentage:
        render.resolution_percentage = args.resolution_percentage
    if render.engine == "CYCLES":
        cycles = scene.cycles
        if args.samples:
            cycles.samples = args.samples
        if args.noise_threshold is not None:
            cycles.use_adaptive_sampling = True
            cycles.adaptive_threshold = args.noise_threshold
        if args.denoise:
            cycles.use_denoising = args.denoise == "on"
    elif args.samples or args.noise_threshold is not None or args.denoise:
        sys.exit("--samples, --noise-threshold and --denoise apply to Cycles only")
    render.use_persistent_data = args.persistent_data == "on"


def fingerprint(scene, bpy, device: str | None = None) -> dict:
    """The settings that change pixels. A resume with different ones would mix looks."""
    render, view = scene.render, scene.view_settings
    image = render.image_settings
    found = {
        "engine": render.engine,
        "resolution": [render.resolution_x, render.resolution_y, render.resolution_percentage],
        "format": [image.file_format, image.color_mode, image.color_depth],
        "view": [view.view_transform, view.look, round(view.exposure, 4), round(view.gamma, 4)],
        "motion_blur": [render.use_motion_blur, round(render.motion_blur_shutter, 4)],
        "compositing": render.use_compositing,
        "scene": scene.name,
    }
    if image.file_format.startswith("OPEN_EXR"):
        found["exr_codec"] = image.exr_codec
    if render.engine == "CYCLES":
        c = scene.cycles
        found["cycles"] = {
            "device": device or c.device, "samples": c.samples, "adaptive": c.use_adaptive_sampling,
            "threshold": round(c.adaptive_threshold, 5), "min_samples": c.adaptive_min_samples,
            "time_limit": round(c.time_limit, 3), "denoise": c.use_denoising, "denoiser": c.denoiser,
            "seed": c.seed, "animated_seed": c.use_animated_seed,
            "bounces": [c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces,
                        c.volume_bounces, c.transparent_max_bounces],
        }
    path = bpy.data.filepath
    if path:
        stat = os.stat(path)
        found["blend"] = [os.path.basename(path), stat.st_size, int(stat.st_mtime)]
    return found


def check_manifest(folder: Path, current: dict, accept: bool) -> None:
    path = folder / MANIFEST
    if path.is_file():
        previous = json.loads(path.read_text(encoding="utf-8"))
        changed = sorted(k for k in set(previous) | set(current) if previous.get(k) != current.get(k))
        if changed and not accept:
            sys.exit(f"refusing to resume: {', '.join(changed)} differ from {path}. "
                     "Render to a new folder, or pass --accept-settings-change if the change cannot alter pixels.")
        if not changed:
            return
    # Replaced in one step: parallel workers may start on the same folder.
    temporary = folder / f".{MANIFEST}.{os.getpid()}"
    temporary.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def append(log: Path, record: dict) -> None:
    with log.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def main() -> None:
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    try:
        import bpy
    except ImportError:
        parse_args(argv or ["--help"])
        sys.exit("run this inside Blender: blender -b scene.blend --python render_sequence.py -- --output DIR")

    args = parse_args(argv)
    started = time.perf_counter()
    scene = bpy.data.scenes[args.scene] if args.scene else bpy.context.scene
    apply_overrides(scene, args)
    file_format = scene.render.image_settings.file_format
    if file_format not in EXTENSIONS:
        sys.exit(f"output format {file_format} is a video or an unsupported still format; "
                 "pass --format PNG or --format OPEN_EXR and encode afterwards")
    if scene.camera is None:
        sys.exit(f"scene {scene.name!r} has no camera")

    frames = (renderlib.parse_frames(args.frames) if args.frames
              else list(range(scene.frame_start, scene.frame_end + 1, scene.frame_step)))
    warmup = []
    if args.sample:
        chosen = renderlib.stratified_sample(frames, args.sample)
        if not args.no_warmup:
            warmup = [chosen[0]]
        frames = chosen

    folder = Path(args.output).resolve()
    scratch = folder / ".partial"
    scratch.mkdir(parents=True, exist_ok=True)
    log = Path(args.log).resolve() if args.log else folder / "render_log.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    check_manifest(folder, fingerprint(scene, bpy, args.cycles_device), args.accept_settings_change)
    if args.pid_file:
        Path(args.pid_file).write_text(str(os.getpid()), encoding="utf-8")

    extension = EXTENSIONS[file_format]
    stats: list[tuple[float, str]] = []
    bpy.app.handlers.render_stats.append(lambda *a: stats.append((time.perf_counter(), str(a[0]))))

    todo = []
    for frame in frames:
        target = folder / (renderlib.frame_name(args.name, frame) + extension)
        if not args.force and target.is_file() and framecheck.check_file(target).status in ("ok", "unverified"):
            continue
        todo.append((frame, target))
    print(f"RENDER_PLAN total={len(frames)} skipped={len(frames) - len(todo)} to_render={len(todo)}", flush=True)
    if warmup and todo:
        todo.insert(0, (warmup[0], None))

    rendered = 0
    for index, (frame, target) in enumerate(todo):
        name = renderlib.frame_name(args.name, frame) + extension
        temporary = scratch / f"{os.getpid()}_{name}"
        scene.frame_set(frame)
        scene.render.filepath = str(temporary)
        stats.clear()
        before = time.perf_counter()
        bpy.ops.render.render(write_still=True, scene=scene.name)
        seconds = time.perf_counter() - before
        sampling = next((t for t, text in stats if "Sample " in text), None)
        written = framecheck.check_file(temporary) if temporary.is_file() else None
        if written is None or written.status not in ("ok", "unverified"):
            detail = "nothing written" if written is None else f"{written.status}: {written.detail}"
            sys.exit(f"frame {frame} failed verification ({detail})")
        size = temporary.stat().st_size
        if target is None:
            temporary.unlink()
        else:
            os.replace(temporary, target)
            rendered += 1
            for leftover in scratch.iterdir():  # what a killed process left of this frame
                if leftover.name.partition("_")[2] == name:
                    leftover.unlink(missing_ok=True)
        record = {
            "event": "frame", "frame": frame, "seconds": round(seconds, 4),
            "first_in_process": index == 0,
            "warmup": target is None, "bytes": size, "pid": os.getpid(), "time": round(time.time(), 1),
        }
        if sampling is not None:
            record["before_sampling_seconds"] = round(sampling - before, 4)
        append(log, record)
        if args.pid_file:  # rewritten so that the supervisor sees progress
            Path(args.pid_file).write_text(str(os.getpid()), encoding="utf-8")
        print(f"RENDER_FRAME frame={frame} seconds={seconds:.2f}{' warmup' if target is None else ''}", flush=True)

    append(log, {"event": "session", "pid": os.getpid(), "rendered": rendered,
                 "script_seconds": round(time.perf_counter() - started, 4), "time": round(time.time(), 1)})
    if args.pid_file:
        Path(args.pid_file).unlink(missing_ok=True)
    try:
        scratch.rmdir()
    except OSError:
        pass
    print(f"RENDER_DONE rendered={rendered}", flush=True)


if __name__ == "__main__":
    main()
