import json

import pytest

import find_bad_frames
import framecheck


def check(tmp_path, data, name="f.png"):
    path = tmp_path / name
    path.write_bytes(data)
    return framecheck.check_file(path)


@pytest.mark.parametrize("fraction", [0.02, 0.4, 0.9, 0.999])
def test_truncated_png(tmp_path, make_png, fraction):
    data = make_png(64, 64)
    assert check(tmp_path, data).status == "ok"
    assert check(tmp_path, data[:int(len(data) * fraction)]).status == "truncated"


def test_png_bit_flip_is_corrupt(tmp_path, make_png):
    data = bytearray(make_png())
    data[45] ^= 1
    assert check(tmp_path, bytes(data)).status == "corrupt"


@pytest.mark.parametrize("multipart", [False, True])
@pytest.mark.parametrize("compression", [0, 3])
def test_exr_complete_and_truncated(tmp_path, make_exr, multipart, compression):
    data = make_exr(compression=compression, multipart=multipart)
    result = check(tmp_path, data, "f.exr")
    assert (result.status, result.width, result.height) == ("ok", 8, 20)
    assert check(tmp_path, data[:-1], "f.exr").status == "truncated"
    assert check(tmp_path, data[:len(data) // 2], "f.exr").status == "truncated"


def test_exr_unfinished_offset_table(tmp_path, make_exr):
    data = bytearray(make_exr())
    header_end = data.index(b"\0\0", data.index(b"dataWindow") + 30)
    table = len(data) - 2 * (8 + 12) - 16
    assert table > header_end - 16
    data[table:table + 8] = bytes(8)
    result = check(tmp_path, bytes(data), "f.exr")
    assert result.status == "truncated" and "never written" in result.detail


def test_jpeg_markers(tmp_path):
    frame = b"\xff\xc0\x00\x0b\x08\x00\x04\x00\x06\x01\x01\x11\x00"
    data = b"\xff\xd8" + frame + b"\xff\xd9"
    result = check(tmp_path, data, "f.jpg")
    assert (result.status, result.width, result.height) == ("ok", 6, 4)
    assert check(tmp_path, data[:-2], "f.jpg").status == "truncated"


def test_empty_and_unknown(tmp_path):
    assert check(tmp_path, b"").status == "empty"
    assert check(tmp_path, b"II*\0data", "f.tif").status == "unverified"


def test_sequence_report(tmp_path, make_png, capsys):
    good = make_png(16, 8, level=0)
    for frame in range(1, 11):
        (tmp_path / f"frame_{frame:04d}.png").write_bytes(good)
    (tmp_path / "frame_0003.png").unlink()
    (tmp_path / "frame_0004.png").write_bytes(b"")
    (tmp_path / "frame_0005.png").write_bytes(good[:-20])
    (tmp_path / "frame_0006.png").write_bytes(make_png(8, 8, level=0))
    (tmp_path / "frame_0007.png").write_bytes(make_png(16, 8, level=9, flat=True))
    code = find_bad_frames.main([str(tmp_path), "--frames", "1-11", "--size", "16x8",
                                 "--small-ratio", "0.5", "--json"])
    report = json.loads(capsys.readouterr().out)
    assert code == 1
    statuses = {p["frame"]: p["status"] for p in report["problems"]}
    assert statuses == {3: "missing", 4: "empty", 5: "truncated", 6: "wrong_size", 11: "missing"}
    assert report["rerender"] == "3-6,11"
    assert [s["frame"] for s in report["suspects"]] == [7]


def test_clean_sequence_exits_zero(tmp_path, make_png):
    for frame in (1, 2):
        (tmp_path / f"frame_{frame:04d}.png").write_bytes(make_png())
    assert find_bad_frames.main([str(tmp_path)]) == 0


def test_pattern_with_digits_after_the_number(tmp_path, make_png):
    for frame in (1, 2):
        (tmp_path / f"shot_{frame:04d}_v0000.png").write_bytes(make_png())
    report = find_bad_frames.inspect(tmp_path, [1, 2], pattern="shot_####_v0000")
    assert report["good"] == 2


def test_stale_frames(tmp_path, make_png):
    import os
    (tmp_path / "frame_0001.png").write_bytes(make_png())
    os.utime(tmp_path / "frame_0001.png", (1000, 1000))
    blend = tmp_path / "shot.blend"
    blend.write_bytes(b"x")
    report = find_bad_frames.inspect(tmp_path, [1], newer_than=blend)
    assert report["problems"][0]["status"] == "stale"
