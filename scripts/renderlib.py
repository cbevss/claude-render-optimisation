"""Pure logic shared by the render-optimisation tools: frame ranges, output names,
timing logs, estimation and chunk planning. Standard library only, no bpy.
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

# Two-sided 95 % Student t critical values for 1 to 30 degrees of freedom.
T95 = (
    12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228,
    2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
    2.080, 2.074, 2.069, 2.064, 2.060, 2.056, 2.052, 2.048, 2.045, 2.042,
)

_RANGE = re.compile(r"(-?\d+)(?:-(-?\d+)(?:x(\d+))?)?")


def parse_frames(spec: str) -> list[int]:
    """'1-10,15,20-40x5' to a sorted list of unique frame numbers."""
    frames: set[int] = set()
    for part in spec.replace(" ", "").split(","):
        match = _RANGE.fullmatch(part)
        if not match:
            raise ValueError(f"bad frame range {part!r}; use forms such as 12, 1-240 or 1-240x4")
        start = int(match.group(1))
        end = int(match.group(2)) if match.group(2) is not None else start
        step = int(match.group(3) or 1)
        if end < start or step < 1:
            raise ValueError(f"bad frame range {part!r}: end before start or zero step")
        frames.update(range(start, end + 1, step))
    return sorted(frames)


def format_frames(frames: list[int]) -> str:
    """Inverse of parse_frames: collapse sorted frames into runs with a constant step."""
    items = sorted(set(frames))
    parts: list[str] = []
    i = 0
    while i < len(items):
        j = i
        if i + 2 < len(items):
            step = items[i + 1] - items[i]
            while j + 1 < len(items) and items[j + 1] - items[j] == step:
                j += 1
            if j - i < 2:
                j = i
        if j == i and i + 1 < len(items) and items[i + 1] - items[i] == 1:
            j = i + 1
        if j == i:
            parts.append(str(items[i]))
        else:
            step = items[i + 1] - items[i]
            parts.append(f"{items[i]}-{items[j]}" + ("" if step == 1 else f"x{step}"))
        i = j + 1
    return ",".join(parts)


def frame_name(pattern: str, frame: int) -> str:
    """Replace the last run of '#' with the zero-padded frame number (Blender's convention)."""
    runs = list(re.finditer(r"#+", pattern))
    if not runs:
        raise ValueError(f"pattern {pattern!r} needs a run of # for the frame number")
    last = runs[-1]
    width = last.end() - last.start()
    return f"{pattern[:last.start()]}{frame:0{width}d}{pattern[last.end():]}"


def stratified_sample(frames: list[int], count: int) -> list[int]:
    """The middle frame of each of `count` equal slices of the range.

    Systematic sampling covers the whole timeline without favouring the ends,
    which random picks of a handful of frames can easily miss.
    """
    if count < 1:
        raise ValueError("sample count must be at least 1")
    if count >= len(frames):
        return list(frames)
    width = len(frames) / count
    return [frames[int((i + 0.5) * width)] for i in range(count)]


def read_log(path: Path) -> list[dict]:
    """Read a JSON-lines render log, ignoring a torn last line left by a killed process."""
    records = []
    if not path.is_file():
        return records
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            records.append(item)
    return records


def frame_times(records: list[dict]) -> tuple[dict[int, float], list[tuple[int, float]]]:
    """Split a log into warm times {frame: seconds} and cold first frames [(frame, seconds)].

    The first frame a Blender process renders also pays for kernel loading,
    BVH building and texture loading, so it must not enter the per-frame mean.
    A later record for the same frame replaces an earlier one.
    """
    warm: dict[int, float] = {}
    cold: list[tuple[int, float]] = []
    for item in records:
        if item.get("event") != "frame":
            continue
        if item.get("first_in_process"):
            cold.append((int(item["frame"]), float(item["seconds"])))
        else:
            warm[int(item["frame"])] = float(item["seconds"])
    return warm, cold


def interpolate_cost(frame: int, known: dict[int, float]) -> float:
    """Piecewise-linear cost of a frame from measured frames, held flat beyond the ends."""
    if frame in known:
        return known[frame]
    keys = sorted(known)
    if not keys:
        raise ValueError("no measured frames")
    if frame <= keys[0]:
        return known[keys[0]]
    if frame >= keys[-1]:
        return known[keys[-1]]
    low = max(k for k in keys if k < frame)
    high = min(k for k in keys if k > frame)
    weight = (frame - low) / (high - low)
    return known[low] * (1 - weight) + known[high] * weight


def estimate(frames: list[int], warm: dict[int, float], cold: list[tuple[int, float]], *,
             launches: int = 1, launch_overhead: float = 0.0, workers: int = 1,
             safety: float = 1.0) -> dict:
    """Total render time from sampled frame times.

    The point value interpolates cost along the timeline; the half-width is the
    95 % interval of the sample mean with the finite population correction. The
    extra cost of a cold first frame is judged against the same frame when warm.
    """
    if not warm:
        raise ValueError("no warm frame times: sample at least two frames in one process")
    if launches < 1 or workers < 1 or safety <= 0:
        raise ValueError("launches and workers must be at least 1 and safety positive")
    values = [warm[k] for k in sorted(warm)]
    n, total_frames = len(values), len(frames)
    mean = sum(values) / n
    point = sum(interpolate_cost(f, warm) for f in frames)
    half = None
    spread = 0.0
    if n > 1:
        spread = math.sqrt(sum((v - mean) ** 2 for v in values) / (n - 1))
        critical = T95[n - 2] if n - 1 <= len(T95) else 1.96
        correction = math.sqrt(max(total_frames - n, 0) / max(total_frames - 1, 1))
        half = critical * spread / math.sqrt(n) * correction * total_frames
    cold_extra = max(sum(s - interpolate_cost(f, warm) for f, s in cold) / len(cold), 0.0) if cold else 0.0
    overhead = launches * (launch_overhead + cold_extra)
    high = point + (half or 0.0) + overhead
    warnings = []
    if n < 5:
        warnings.append(f"only {n} warm samples; the interval is very wide or meaningless below 5")
    if min(values) > 0 and max(values) / min(values) > 2:
        warnings.append("frame times differ by more than 2x; sample more densely around the slow section")
    if min(frames) < min(warm) - len(frames) * 0.2 or max(frames) > max(warm) + len(frames) * 0.2:
        warnings.append("more than a fifth of the range lies outside the sampled frames (extrapolated)")
    return {
        "frames": total_frames,
        "samples_used": n,
        "seconds_per_frame_mean": mean,
        "seconds_per_frame_min": min(values),
        "seconds_per_frame_max": max(values),
        "seconds_per_frame_stdev": spread,
        "render_seconds": point,
        "mean_based_seconds": mean * total_frames,
        "interval_95_half_width_seconds": half,
        "overhead_seconds": overhead,
        "total_seconds": point + overhead,
        "planning_seconds": high * safety,
        "safety_factor": safety,
        "workers": workers,
        "wall_clock_seconds": high * safety / workers,
        "warnings": warnings,
    }


def plan_chunks(frames: list[int], costs: dict[int, float], *, workers: int = 1,
                launch_overhead: float = 0.0, max_overhead: float = 0.05,
                max_chunk_seconds: float = 1800.0, chunks_per_worker: int = 4) -> dict:
    """Contiguous chunks of similar predicted cost, assigned longest-first to workers.

    A chunk must be long enough that the launch cost stays under `max_overhead`
    of its duration, and short enough to leave several chunks per worker so that
    one slow chunk does not decide the finish time.
    """
    if not frames:
        raise ValueError("no frames to plan")
    if not 0 < max_overhead < 1:
        raise ValueError("max_overhead must be between 0 and 1")
    if workers < 1 or chunks_per_worker < 1:
        raise ValueError("workers and chunks_per_worker must be at least 1")
    ordered = sorted(frames)
    cost = {f: interpolate_cost(f, costs) if costs else 1.0 for f in ordered}
    total = sum(cost.values())
    floor = launch_overhead * (1 - max_overhead) / max_overhead
    balance = min(total / (workers * chunks_per_worker), max_chunk_seconds)
    target = max(floor, balance)
    count = max(1, min(len(ordered), round(total / target))) if target > 0 else 1
    chunks: list[list[int]] = []
    current: list[int] = []
    done = 0.0
    for index, frame in enumerate(ordered):
        current.append(frame)
        done += cost[frame]
        boundary = total * (len(chunks) + 1) / count
        remaining = len(ordered) - index - 1
        if remaining and len(chunks) < count - 1 and done + cost[ordered[index + 1]] / 2 >= boundary:
            chunks.append(current)
            current = []
    chunks.append(current)
    listed = [
        {"id": i, "frames": format_frames(c), "count": len(c),
         "predicted_seconds": sum(cost[f] for f in c) + launch_overhead}
        for i, c in enumerate(chunks)
    ]
    loads = [0.0] * workers
    for chunk in sorted(listed, key=lambda c: (-c["predicted_seconds"], c["id"])):
        slot = loads.index(min(loads))
        chunk["worker"] = slot
        loads[slot] += chunk["predicted_seconds"]
    return {
        "frames": len(ordered), "workers": workers, "chunks": listed,
        "target_chunk_seconds": target, "launch_overhead_seconds": launch_overhead,
        "predicted_compute_seconds": sum(loads), "predicted_wall_seconds": max(loads),
        "overhead_fraction": launch_overhead * len(listed) / sum(loads) if sum(loads) else 0.0,
    }


def human_time(seconds: float) -> str:
    """Compact duration such as '2 h 05 min'. Never days: a render day is rarely 24 hours."""
    if seconds < 90:
        return f"{seconds:.1f} s"
    minutes = seconds / 60
    if minutes < 90:
        return f"{minutes:.1f} min"
    hours, rest = divmod(round(minutes), 60)
    return f"{hours} h {rest:02d} min"
