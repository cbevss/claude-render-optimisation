# Changelog

The format follows [Keep a Changelog](https://keepachangelog.com/).

## [1.0.0] - 2026-12-22

### Added

- SKILL.md with a sample, estimate, plan, render, verify workflow and acceptance criteria.
- `estimate_render.py`: total render time from sampled frames, with a sampling interval, safety factor and deadline check.
- `plan_chunks.py`: cost-balanced chunks assigned to workers, optionally skipping finished frames.
- `render_sequence.py`: resumable Blender renderer with write-then-rename, verification, timing log and settings manifest.
- `run_chunks.py`: one Blender process per chunk with retries, stall and start-up limits, clean interruption and `--only-worker` for splitting a plan.
- `find_bad_frames.py` and `framecheck.py`: missing, empty, truncated, corrupt, wrong-sized, stale and suspiciously small PNG, OpenEXR and JPEG frames.
- `budget.py` with a JSON worksheet and schema.
- `encode_benchmark.py`: FFmpeg preset time, size and SSIM.
- Examples: estimate from committed logs, kill-and-resume on a procedural shot, Cycles trade-off and Remotion concurrency measurements.
- Reference documents on fundamentals, workflows, measurements, advanced technique, quality control, compatibility and troubleshooting.
- Tests for the maths, the integrity checks, the command lines and the supervisor's retry.
