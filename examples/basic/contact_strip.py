#!/usr/bin/env python3
"""Put a few rendered frames side by side, to show what a sample looks like.

    python examples/basic/contact_strip.py out/full --frames 1,24,48 --out out/strip.jpg

Needs Pillow.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import renderlib  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Make a strip of rendered frames.")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--frames", default="1,24,48")
    parser.add_argument("--width", type=int, default=960, help="width of the finished strip")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    from PIL import Image

    frames = renderlib.parse_frames(args.frames)
    tiles = []
    for frame in frames:
        with Image.open(args.folder / (renderlib.frame_name("frame_####", frame) + ".png")) as image:
            width = args.width // len(frames)
            tiles.append(image.convert("RGB").resize((width, round(image.height * width / image.width)),
                                                     Image.LANCZOS))
    sheet = Image.new("RGB", (sum(t.width for t in tiles), tiles[0].height))
    for index, tile in enumerate(tiles):
        sheet.paste(tile, (index * tile.width, 0))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(args.out, quality=90)
    return 0


if __name__ == "__main__":
    sys.exit(main())
