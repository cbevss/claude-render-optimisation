"""Tests that need FFmpeg or Blender; they skip when the tool is absent."""
import json
import shutil
import subprocess
import sys

import pytest

import encode_benchmark
import find_bad_frames
from conftest import ROOT, SCRIPTS, find_blender

FFMPEG = shutil.which("ffmpeg")


@pytest.mark.skipif(FFMPEG is None, reason="FFmpeg not on PATH")
def test_benchmark_on_generated_clip(tmp_path):
    clip = tmp_path / "clip.mp4"
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=24:duration=1",
                    "-c:v", "libx264", "-qp", "0", str(clip)], check=True, stdin=subprocess.DEVNULL)
    rows = encode_benchmark.benchmark(FFMPEG, str(clip), 24, [("libx264", "veryfast", 18)], 2, 1)
    assert rows[0]["bytes"] > 0 and 0.9 < rows[0]["ssim"] <= 1.0


@pytest.mark.skipif(find_blender() is None, reason="Blender not on PATH and neither BLENDER nor BLENDER_WRAPPER set")
def test_render_resume_and_manifest(tmp_path):
    blender = find_blender()
    prefix = [sys.executable, blender] if blender.endswith(".py") else [blender]
    blend = tmp_path / "demo.blend"

    def run(*args):
        return subprocess.run(prefix + ["-b", *args], capture_output=True, text=True, errors="replace")

    built = run("--python-exit-code", "1", "--python", str(ROOT / "examples" / "demo_scene.py"),
                "--", "--out", str(blend))
    assert built.returncode == 0, built.stdout + built.stderr
    out = tmp_path / "frames"
    render = [str(blend), "--python-exit-code", "1", "--python", str(SCRIPTS / "render_sequence.py"), "--",
              "--output", str(out), "--frames", "1-3", "--samples", "4", "--resolution-percentage", "25"]
    first = run(*render)
    assert "RENDER_DONE rendered=3" in first.stdout, first.stdout + first.stderr
    frame = out / "frame_0002.png"
    frame.write_bytes(frame.read_bytes()[:100])
    second = run(*render)
    assert "skipped=2 to_render=1" in second.stdout, second.stdout + second.stderr
    assert find_bad_frames.inspect(out, [1, 2, 3], size=(120, 68))["rerender"] in ("", "1-3")
    assert not find_bad_frames.inspect(out, [1, 2, 3])["problems"]
    changed = run(*[a if a != "4" else "8" for a in render])
    assert changed.returncode != 0
    assert "refusing to resume" in changed.stdout + changed.stderr
    records = [json.loads(x) for x in (out / "render_log.jsonl").read_text().splitlines()]
    assert [r["frame"] for r in records if r["event"] == "frame"] == [1, 2, 3, 2]
