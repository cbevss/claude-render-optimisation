import json
import math

import pytest

import renderlib


def test_parse_and_format_round_trip():
    for spec in ("1-10", "5", "1-240x8", "1,3,7-9", "-3-3"):
        frames = renderlib.parse_frames(spec)
        assert renderlib.parse_frames(renderlib.format_frames(frames)) == frames
    assert renderlib.parse_frames("1-10x3") == [1, 4, 7, 10]
    assert renderlib.format_frames([1, 2, 3, 9]) == "1-3,9"


@pytest.mark.parametrize("bad", ["", "a", "9-1", "1-9x0", "1.5"])
def test_bad_ranges_are_rejected(bad):
    with pytest.raises(ValueError):
        renderlib.parse_frames(bad)


def test_frame_name_uses_last_hash_run():
    assert renderlib.frame_name("shot_####", 7) == "shot_0007"
    assert renderlib.frame_name("v##_###", 12) == "v##_012"
    with pytest.raises(ValueError):
        renderlib.frame_name("frame", 1)


def test_stratified_sample_takes_middle_of_each_slice():
    frames = list(range(1, 101))
    assert renderlib.stratified_sample(frames, 4) == [13, 38, 63, 88]
    assert renderlib.stratified_sample([1, 2, 3], 10) == [1, 2, 3]


def test_log_skips_cold_frames_and_torn_lines(tmp_path):
    log = tmp_path / "log.jsonl"
    rows = [{"event": "frame", "frame": 1, "seconds": 30, "first_in_process": True},
            {"event": "frame", "frame": 2, "seconds": 10},
            {"event": "frame", "frame": 2, "seconds": 11},
            {"event": "session"}]
    log.write_text("".join(json.dumps(r) + "\n" for r in rows) + '{"event": "fra', encoding="utf-8")
    warm, cold = renderlib.frame_times(renderlib.read_log(log))
    assert warm == {2: 11.0}
    assert cold == [(1, 30.0)]


def test_interpolation_is_linear_and_flat_outside():
    known = {10: 2.0, 20: 4.0}
    assert renderlib.interpolate_cost(15, known) == 3.0
    assert renderlib.interpolate_cost(1, known) == 2.0
    assert renderlib.interpolate_cost(99, known) == 4.0


def test_estimate_known_answer():
    frames = list(range(1, 101))
    warm = {13: 10.0, 38: 12.0, 63: 14.0, 88: 16.0}
    report = renderlib.estimate(frames, warm, [(13, 25.0)], launches=2, launch_overhead=5.0)
    stdev = math.sqrt(sum((v - 13) ** 2 for v in warm.values()) / 3)
    half = 3.182 * stdev / 2 * math.sqrt(96 / 99) * 100
    assert report["interval_95_half_width_seconds"] == pytest.approx(half)
    assert report["mean_based_seconds"] == pytest.approx(1300)
    assert report["overhead_seconds"] == pytest.approx(2 * (5 + 15))  # 25 cold against 10 warm for frame 13
    assert report["planning_seconds"] == pytest.approx(report["render_seconds"] + half + 40)
    assert any("only 4" in w for w in report["warnings"])


def test_estimate_of_constant_cost_has_no_interval():
    report = renderlib.estimate(list(range(1, 11)), {f: 2.0 for f in range(1, 11)}, [])
    assert report["render_seconds"] == 20
    assert report["interval_95_half_width_seconds"] == 0


def test_estimate_needs_warm_samples():
    with pytest.raises(ValueError):
        renderlib.estimate([1, 2], {}, [(1, 3.0)])


def test_plan_covers_every_frame_once_and_balances_cost():
    frames = list(range(1, 241))
    costs = {1: 1.0, 120: 1.0, 240: 9.0}
    plan = renderlib.plan_chunks(frames, costs, workers=3, launch_overhead=2.0)
    covered = [f for c in plan["chunks"] for f in renderlib.parse_frames(c["frames"])]
    assert covered == frames
    seconds = [c["predicted_seconds"] for c in plan["chunks"]]
    assert max(seconds) < 1.5 * min(seconds)
    assert plan["chunks"][0]["count"] > plan["chunks"][-1]["count"]
    assert plan["predicted_wall_seconds"] < plan["predicted_compute_seconds"] / 3 * 1.2


def test_launch_overhead_forces_longer_chunks():
    frames = list(range(1, 101))
    costs = {50: 1.0}
    cheap = renderlib.plan_chunks(frames, costs, workers=4, launch_overhead=0.0)
    dear = renderlib.plan_chunks(frames, costs, workers=4, launch_overhead=2.0, max_overhead=0.05)
    assert len(dear["chunks"]) < len(cheap["chunks"])
    assert dear["target_chunk_seconds"] == pytest.approx(38.0)


def test_human_time():
    assert renderlib.human_time(41) == "41.0 s"
    assert renderlib.human_time(7500) == "2 h 05 min"
    assert renderlib.human_time(310000) == "86 h 07 min"
