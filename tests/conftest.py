import os
import shutil
import struct
import sys
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))


def png_bytes(width=16, height=8, level=6, flat=False):
    """A valid 8-bit RGB PNG built from the specification, for integrity tests."""
    def chunk(kind, body):
        return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))

    rows = b"".join(b"\0" + bytes(0 if flat else (x * 7 + y * 13) % 256 for x in range(width * 3)) for y in range(height))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, level)) + chunk(b"IEND", b""))


def exr_bytes(width=8, height=20, compression=3, multipart=False):
    """A scanline OpenEXR container with dummy chunk payloads, following the file layout document."""
    def attr(name, kind, value):
        return name.encode() + b"\0" + kind.encode() + b"\0" + struct.pack("<i", len(value)) + value

    lines = {0: 1, 3: 16}[compression]
    count = -(-height // lines)
    header = (attr("compression", "compression", bytes([compression]))
              + attr("dataWindow", "box2i", struct.pack("<4i", 0, 0, width - 1, height - 1)))
    if multipart:
        header += attr("chunkCount", "int", struct.pack("<i", count)) + attr("type", "string", b"scanlineimage")
    version = 2 | (0x1000 if multipart else 0)
    start = b"\x76\x2f\x31\x01" + struct.pack("<I", version) + header + b"\0" + (b"\0" if multipart else b"")
    offset = len(start) + 8 * count
    table, chunks = b"", b""
    for i in range(count):
        chunk = (struct.pack("<i", 0) if multipart else b"") + struct.pack("<ii", i * lines, 12) + bytes(12)
        table += struct.pack("<Q", offset)
        offset += len(chunk)
        chunks += chunk
    return start + table + chunks


def find_blender():
    """BLENDER names the executable; BLENDER_WRAPPER may name a .py script that forwards to it."""
    value = os.environ.get("BLENDER_WRAPPER") or os.environ.get("BLENDER") or shutil.which("blender")
    return value if value and (Path(value).is_file() or shutil.which(value)) else None


@pytest.fixture
def make_png():
    return png_bytes


@pytest.fixture
def make_exr():
    return exr_bytes
