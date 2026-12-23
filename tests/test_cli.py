import _thread
import json
import subprocess
import sys
import threading
import time

import pytest

import budget
import encode_benchmark
import estimate_render
import plan_chunks
import render_sequence
import renderlib
import run_chunks
from conftest import ROOT, SCRIPTS

CLIS = ["estimate_render.py", "plan_chunks.py", "find_bad_frames.py", "run_chunks.py", "budget.py",
        "encode_benchmark.py", "render_sequence.py"]


@pytest.mark.parametrize("script", CLIS)
def test_help_exits_zero(script):
    done = subprocess.run([sys.executable, str(SCRIPTS / script), "--help"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert "usage" in done.stdout


def test_estimate_deadline_exit_codes(capsys):
    args = ["--times", "25:60,75:60", "--frames", "1-100", "--safety", "1", "--json"]
    assert estimate_render.main(args + ["--deadline", "2"]) == 0
    assert estimate_render.main(args + ["--deadline", "1"]) == 1
    out = capsys.readouterr().out
    assert '"required_seconds_per_frame": 36.0' in out


def test_plan_skips_finished_frames(tmp_path, make_png):
    done = tmp_path / "frames"
    done.mkdir()
    for frame in range(1, 6):
        (done / f"frame_{frame:04d}.png").write_bytes(make_png())
    out = tmp_path / "plan.json"
    assert plan_chunks.main(["--frames", "1-20", "--done-dir", str(done), "--out", str(out)]) == 0
    plan = json.loads(out.read_text(encoding="utf-8"))
    assert plan["frames"] == 15


FAKE_BLENDER = '''
import pathlib, sys
sys.path.insert(0, {scripts!r})
sys.path.insert(0, {tests!r})
import renderlib
from conftest import png_bytes
args = sys.argv[sys.argv.index("--") + 1:]
out = pathlib.Path(args[args.index("--output") + 1])
frames = renderlib.parse_frames(args[args.index("--frames") + 1])
marker = out / "crashed_once"
for index, frame in enumerate(frames):
    if not marker.exists() and index == 2:
        marker.write_text("x")
        (out / f"frame_{{frame:04d}}.png").write_bytes(png_bytes()[:30])
        sys.exit(9)
    (out / f"frame_{{frame:04d}}.png").write_bytes(png_bytes())
'''


def test_supervisor_retries_after_a_crash(tmp_path, capsys):
    fake = tmp_path / "fake_blender.py"
    fake.write_text(FAKE_BLENDER.format(scripts=str(SCRIPTS), tests=str(ROOT / "tests")), encoding="utf-8")
    blend = tmp_path / "shot.blend"
    blend.write_bytes(b"x")
    out = tmp_path / "frames"
    code = run_chunks.main(["--blend", str(blend), "--frames", "1-8", "--chunk-size", "8",
                            "--output", str(out), "--blender", str(fake)])
    assert code == 0
    launches = [json.loads(line) for line in (out / "render_log.jsonl").read_text().splitlines()]
    assert [x["exit_code"] for x in launches] == [9, 0]
    assert launches[1]["frames"] == "3-8"


def test_supervisor_reports_persistent_failure(tmp_path):
    fake = tmp_path / "fail.py"
    fake.write_text("import sys; sys.exit(3)\n", encoding="utf-8")
    blend = tmp_path / "shot.blend"
    blend.write_bytes(b"x")
    assert run_chunks.main(["--blend", str(blend), "--frames", "1-4", "--output", str(tmp_path / "o"),
                            "--blender", str(fake), "--retries", "1"]) == 1


def test_budget_template_matches_schema_and_computes():
    job = json.loads((ROOT / "templates" / "budget.json").read_text(encoding="utf-8"))
    schema = json.loads((ROOT / "templates" / "budget.schema.json").read_text(encoding="utf-8"))
    assert set(schema["required"]) <= set(job)
    assert set(job) <= set(schema["properties"])
    shot_schema = schema["properties"]["shots"]["items"]
    for shot in job["shots"]:
        assert set(shot_schema["required"]) <= set(shot) <= set(shot_schema["properties"])
    report = budget.compute(job)
    assert report["available_seconds"] == 4 * 14 * 3600 * 0.7
    assert not report["fits"]
    at_ceiling = sum(s["frames"] * s["max_seconds_per_frame"] * s["full_renders"]
                     + s["encode_seconds"] * s["full_renders"] for s in report["shots"])
    assert at_ceiling == pytest.approx(report["available_seconds"])


def test_budget_rejects_bad_input():
    with pytest.raises(ValueError):
        budget.compute({"days_until_delivery": 1, "render_hours_per_day": 25, "machines": 1, "shots": []})


def test_encode_case_and_ssim_parsing():
    assert encode_benchmark.parse_case("libx264:slow:18") == ("libx264", "slow", 18)
    with pytest.raises(ValueError):
        encode_benchmark.parse_case("libx264:slow")
    assert encode_benchmark.parse_ssim("[Parsed_ssim] SSIM Y:0.9 U:0.9 V:0.9 All:0.987654 (19.0)") == 0.987654


HANGING_BLENDER = '''
import os, pathlib, sys, time
sys.path.insert(0, {scripts!r})
sys.path.insert(0, {tests!r})
import renderlib
from conftest import png_bytes
args = sys.argv[sys.argv.index("--") + 1:]
out = pathlib.Path(args[args.index("--output") + 1])
frames = renderlib.parse_frames(args[args.index("--frames") + 1])
pathlib.Path(args[args.index("--pid-file") + 1]).write_text(str(os.getpid()))
marker = out / "hung_once"
for index, frame in enumerate(frames):
    if not marker.exists() and index == 1:
        marker.write_text("x")
        time.sleep(120)
    (out / f"frame_{{frame:04d}}.png").write_bytes(png_bytes())
'''


def test_supervisor_kills_a_stalled_render_and_resumes(tmp_path):
    fake = tmp_path / "hang.py"
    fake.write_text(HANGING_BLENDER.format(scripts=str(SCRIPTS), tests=str(ROOT / "tests")), encoding="utf-8")
    blend = tmp_path / "shot.blend"
    blend.write_bytes(b"x")
    out = tmp_path / "frames"
    # The .py "executable" is started through this interpreter, so the pid it writes is the child's own.
    code = run_chunks.main(["--blend", str(blend), "--frames", "1-4", "--output", str(out),
                            "--blender", str(fake), "--stall-seconds", "2"])
    assert code == 0
    launches = [json.loads(line) for line in (out / "render_log.jsonl").read_text().splitlines()]
    assert [x["stalled"] for x in launches] == [True, False]
    assert launches[1]["frames"] == "2-4"


def test_stall_is_judged_per_process(tmp_path):
    """One worker hangs while the other keeps finishing frames; the busy one must not hide it."""
    fake = tmp_path / "mixed.py"
    fake.write_text(HANGING_BLENDER.format(scripts=str(SCRIPTS), tests=str(ROOT / "tests")).replace(
        "if not marker.exists() and index == 1:", "if frames[0] > 2: time.sleep(0.4)\n    elif not marker.exists():"
    ).replace("    (out / f\"frame", "    pathlib.Path(args[args.index('--pid-file') + 1]).write_text(str(os.getpid()))\n"
              "    (out / f\"frame"), encoding="utf-8")
    blend = tmp_path / "shot.blend"
    blend.write_bytes(b"x")
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps({"chunks": [{"frames": "1-2", "worker": 0}, {"frames": "3-30", "worker": 1}]}))
    out = tmp_path / "frames"
    assert run_chunks.main(["--blend", str(blend), "--plan", str(plan), "--output", str(out), "--workers", "2",
                            "--blender", str(fake), "--stall-seconds", "2"]) == 0
    launches = [json.loads(line) for line in (out / "render_log.jsonl").read_text().splitlines()]
    assert [(x["chunk"], x["stalled"]) for x in launches] == [(0, True), (0, False), (1, False)]


def test_start_timeout_ends_a_launch_that_never_loads(tmp_path):
    fake = tmp_path / "hang.py"
    fake.write_text("import time; time.sleep(60)\n", encoding="utf-8")
    blend = tmp_path / "shot.blend"
    blend.write_bytes(b"x")
    assert run_chunks.main(["--blend", str(blend), "--frames", "1", "--output", str(tmp_path / "o"), "--retries", "0",
                            "--blender", str(fake), "--start-timeout", "1"]) == 1
    assert json.loads((tmp_path / "o" / "render_log.jsonl").read_text())["stalled"]


def test_complete_folder_from_an_older_save_is_not_reported_finished(tmp_path, make_png, capsys):
    blend = tmp_path / "shot.blend"
    blend.write_bytes(b"x")
    out = tmp_path / "frames"
    out.mkdir()
    (out / "frame_0001.png").write_bytes(make_png())
    fake = tmp_path / "fail.py"
    fake.write_text("import sys; sys.exit(3)\n", encoding="utf-8")
    command = ["--blend", str(blend), "--frames", "1", "--output", str(out), "--blender", str(fake)]
    stat = blend.stat()
    manifest = out / "render_manifest.json"
    manifest.write_text(json.dumps({"blend": ["shot.blend", stat.st_size, int(stat.st_mtime)]}))
    assert run_chunks.main(command) == 0
    manifest.write_text(json.dumps({"blend": ["shot.blend", stat.st_size + 1, int(stat.st_mtime)]}))
    assert run_chunks.main(command) == 1
    assert "refusing to resume" in capsys.readouterr().err
    assert run_chunks.main(command + ["--", "--accept-settings-change"]) == 0


def test_refusal_is_reported_and_not_retried(tmp_path, capsys):
    fake = tmp_path / "refuse.py"
    fake.write_text("import sys; sys.exit('refusing to resume: cycles differ')\n", encoding="utf-8")
    blend = tmp_path / "shot.blend"
    blend.write_bytes(b"x")
    out = tmp_path / "o"
    assert run_chunks.main(["--blend", str(blend), "--frames", "1", "--output", str(out), "--blender", str(fake)]) == 1
    assert "refusing to resume: cycles differ" in capsys.readouterr().out
    assert len((out / "render_log.jsonl").read_text().splitlines()) == 1


def test_interrupt_stops_the_render_and_keeps_frames(tmp_path):
    fake = tmp_path / "hang.py"
    fake.write_text(HANGING_BLENDER.format(scripts=str(SCRIPTS), tests=str(ROOT / "tests")), encoding="utf-8")
    blend = tmp_path / "shot.blend"
    blend.write_bytes(b"x")
    out = tmp_path / "frames"
    timer = threading.Timer(4, _thread.interrupt_main)
    timer.start()
    began = time.monotonic()
    assert run_chunks.main(["--blend", str(blend), "--frames", "1-4", "--output", str(out), "--blender", str(fake)]) == 130
    assert time.monotonic() - began < 30
    assert [p.name for p in out.glob("frame_*.png")] == ["frame_0001.png"]


def test_reason_prefers_the_error_over_startup_warnings(tmp_path):
    console = tmp_path / "c.txt"
    console.write_text("cycles | WARNING CUEW: Error opening the library\nRuntimeError: out of memory\nBlender quit\n")
    assert run_chunks.reason(console, 0) == "RuntimeError: out of memory"


def test_only_worker_renders_its_share_of_the_plan(tmp_path):
    fake = tmp_path / "fake_blender.py"
    fake.write_text(FAKE_BLENDER.format(scripts=str(SCRIPTS), tests=str(ROOT / "tests")), encoding="utf-8")
    blend = tmp_path / "shot.blend"
    blend.write_bytes(b"x")
    plan = tmp_path / "plan.json"
    assert plan_chunks.main(["--frames", "1-8", "--workers", "2", "--out", str(plan)]) == 0
    mine = [c["frames"] for c in json.loads(plan.read_text())["chunks"] if c["worker"] == 1]
    out = tmp_path / "frames"
    out.mkdir()
    (out / "crashed_once").write_text("x")
    base = ["--blend", str(blend), "--plan", str(plan), "--output", str(out), "--blender", str(fake)]
    assert run_chunks.main(base + ["--only-worker", "1"]) == 0
    assert len(list(out.glob("frame_*.png"))) == sum(len(renderlib.parse_frames(f)) for f in mine) < 8
    with pytest.raises(SystemExit):
        run_chunks.main(base + ["--only-worker", "9"])


def test_cycles_options_pass_through():
    args = render_sequence.parse_args(["--output", "x", "--cycles-device", "OPTIX", "--cycles-print-stats"])
    assert args.cycles_device == "OPTIX" and args.cycles_print_stats


def test_image_pattern_starts_at_the_first_frame_on_disk(tmp_path):
    for frame in (101, 102):
        (tmp_path / f"f_{frame:04d}.png").write_bytes(b"x")
    arguments = encode_benchmark.input_args(str(tmp_path / "f_%04d.png"), 24)
    assert arguments[arguments.index("-start_number") + 1] == "101"
    with pytest.raises(ValueError):
        encode_benchmark.input_args(str(tmp_path / "g_%04d.png"), 24)


def test_supervisor_with_two_workers(tmp_path):
    fake = tmp_path / "fake_blender.py"
    fake.write_text(FAKE_BLENDER.format(scripts=str(SCRIPTS), tests=str(ROOT / "tests")), encoding="utf-8")
    blend = tmp_path / "shot.blend"
    blend.write_bytes(b"x")
    out = tmp_path / "frames"
    out.mkdir()
    (out / "crashed_once").write_text("x")
    assert run_chunks.main(["--blend", str(blend), "--frames", "1-12", "--chunk-size", "3", "--workers", "2",
                            "--output", str(out), "--blender", str(fake)]) == 0
    assert len(list(out.glob("frame_*.png"))) == 12
