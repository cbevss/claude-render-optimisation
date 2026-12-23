"""Structural integrity checks for rendered frames, standard library only.

PNG: every chunk CRC, the IEND trailer and the decompressed pixel length.
OpenEXR: header, chunk offset tables and that every chunk fits inside the file.
JPEG: start and end markers and the frame header (weaker; no pixel decode).
These find truncated and damaged files. They do not judge the picture.
"""
from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Result:
    status: str  # ok, empty, truncated, corrupt, unverified
    detail: str = ""
    width: int | None = None
    height: int | None = None


class Bad(Exception):
    def __init__(self, status: str, detail: str):
        super().__init__(detail)
        self.status = status


def _need(data: bytes, end: int, what: str) -> None:
    if end > len(data):
        raise Bad("truncated", f"file ends inside {what}")


def check_png(data: bytes) -> Result:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise Bad("corrupt", "not a PNG signature")
    pos, header, stream, total = 8, None, zlib.decompressobj(), 0
    while True:
        _need(data, pos + 8, "a chunk header")
        length, kind = struct.unpack_from(">I4s", data, pos)
        _need(data, pos + 12 + length, f"chunk {kind.decode('latin-1')}")
        body = data[pos + 8:pos + 8 + length]
        stored = struct.unpack_from(">I", data, pos + 8 + length)[0]
        if zlib.crc32(kind + body) != stored:
            raise Bad("corrupt", f"CRC mismatch in chunk {kind.decode('latin-1')}")
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            try:
                total += len(stream.decompress(body))
            except zlib.error as problem:
                raise Bad("corrupt", f"pixel data does not decompress: {problem}") from problem
        elif kind == b"IEND":
            break
        pos += 12 + length
    if header is None:
        raise Bad("corrupt", "no IHDR chunk")
    width, height, depth, colour, _, _, interlace = header
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(colour)
    if channels is None or not width or not height:
        raise Bad("corrupt", "invalid IHDR values")
    if not stream.eof:
        raise Bad("corrupt", "pixel stream is incomplete")
    if interlace == 0:
        expected = height * (1 + (width * channels * depth + 7) // 8)
        if total != expected:
            raise Bad("corrupt", f"pixel data is {total} bytes, expected {expected}")
    return Result("ok", "", width, height)


# Scan lines per chunk for each compression code (OpenEXRCore).
EXR_LINES = {0: 1, 1: 1, 2: 1, 3: 16, 4: 32, 5: 16, 6: 32, 7: 32,
             8: 32, 9: 256, 10: 256, 11: 32, 12: 256, 13: 1}


def _cstring(data: bytes, pos: int) -> tuple[str, int]:
    end = data.find(b"\0", pos)
    if end < 0:
        raise Bad("truncated", "file ends inside the header")
    return data[pos:end].decode("latin-1"), end + 1


def check_exr(data: bytes) -> Result:
    if data[:4] != b"\x76\x2f\x31\x01":
        raise Bad("corrupt", "not an OpenEXR magic number")
    _need(data, 8, "the version field")
    version = struct.unpack_from("<I", data, 4)[0]
    tiled, deep, multipart = bool(version & 0x200), bool(version & 0x800), bool(version & 0x1000)
    pos, parts = 8, []
    while True:
        attributes: dict[str, bytes] = {}
        while True:
            name, pos = _cstring(data, pos)
            if not name:
                break
            _, pos = _cstring(data, pos)
            _need(data, pos + 4, "an attribute size")
            size = struct.unpack_from("<i", data, pos)[0]
            if size < 0:
                raise Bad("corrupt", f"negative size for attribute {name}")
            _need(data, pos + 4 + size, f"attribute {name}")
            attributes[name] = data[pos + 4:pos + 4 + size]
            pos += 4 + size
        parts.append(attributes)
        if not multipart:
            break
        _need(data, pos + 1, "the header terminator")
        if data[pos] == 0:
            pos += 1
            break
    tables = []
    width = height = None
    for attributes in parts:
        try:
            x0, y0, x1, y1 = struct.unpack("<4i", attributes["dataWindow"])
            compression = attributes["compression"][0]
        except (KeyError, struct.error, IndexError) as problem:
            raise Bad("corrupt", f"header lacks a required attribute: {problem}") from problem
        w, h = x1 - x0 + 1, y1 - y0 + 1
        if w <= 0 or h <= 0:
            raise Bad("corrupt", "empty data window")
        if width is None:
            width, height = w, h
        kind = attributes.get("type", b"").rstrip(b"\0").decode("latin-1")
        is_tiled = tiled or kind.endswith("tile") or kind == "tiledimage"
        if "chunkCount" in attributes:
            count = struct.unpack("<i", attributes["chunkCount"])[0]
        elif is_tiled:
            tile_x, tile_y, mode = struct.unpack("<IIB", attributes["tiles"])
            if mode & 0x0F:
                return Result("unverified", "mip or rip mapped tiles", width, height)
            count = -(-w // tile_x) * -(-h // tile_y)
        else:
            if compression not in EXR_LINES:
                return Result("unverified", f"unknown compression {compression}", width, height)
            count = -(-h // EXR_LINES[compression])
        if not 0 < count <= 1 << 24:
            raise Bad("corrupt", f"implausible chunk count {count}")
        tables.append((count, is_tiled))
    offsets = []
    for count, is_tiled in tables:
        _need(data, pos + 8 * count, "the chunk offset table")
        offsets.append((struct.unpack_from(f"<{count}Q", data, pos), is_tiled))
        pos += 8 * count
    first_data = pos
    for part, (table, is_tiled) in enumerate(offsets):
        for index, offset in enumerate(table):
            if offset == 0:
                raise Bad("truncated", f"chunk {index} of part {part} was never written")
            if offset < first_data:
                raise Bad("corrupt", f"chunk {index} of part {part} points into the header")
            if deep:
                _need(data, offset + 1, "a deep chunk")
                continue
            head = (4 if multipart else 0) + (16 if is_tiled else 4)
            _need(data, offset + head + 4, f"chunk {index} of part {part}")
            size = struct.unpack_from("<i", data, offset + head)[0]
            if size < 0:
                raise Bad("corrupt", f"negative size in chunk {index}")
            _need(data, offset + head + 4 + size, f"chunk {index} of part {part}")
    if deep:
        return Result("unverified", "deep data: only offsets were checked", width, height)
    return Result("ok", "", width, height)


def check_jpeg(data: bytes) -> Result:
    if data[:2] != b"\xff\xd8":
        raise Bad("corrupt", "not a JPEG start marker")
    if data[-2:] != b"\xff\xd9":
        raise Bad("truncated", "no end-of-image marker")
    pos = 2
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            raise Bad("corrupt", "segment marker expected")
        marker = data[pos + 1]
        if marker == 0xFF:
            pos += 1
            continue
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            pos += 2
            continue
        length = struct.unpack_from(">H", data, pos + 2)[0]
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            _need(data, pos + 9, "the frame header")
            height, width = struct.unpack_from(">HH", data, pos + 5)
            return Result("ok", "markers only, pixels not decoded", width, height)
        if marker == 0xDA:
            break
        pos += 2 + length
    raise Bad("corrupt", "no frame header before the scan data")


CHECKERS = {".png": check_png, ".exr": check_exr, ".jpg": check_jpeg, ".jpeg": check_jpeg}


def check_file(path: Path) -> Result:
    try:
        data = path.read_bytes()
    except OSError as problem:
        return Result("corrupt", f"cannot read: {problem}")
    if not data:
        return Result("empty", "zero bytes (a placeholder or a crash before writing)")
    checker = CHECKERS.get(path.suffix.lower())
    if checker is None:
        return Result("unverified", f"no structural check for {path.suffix or 'files without a suffix'}")
    try:
        return checker(data)
    except Bad as problem:
        return Result(problem.status, str(problem))
    except (struct.error, IndexError, KeyError, ValueError) as problem:
        return Result("corrupt", f"unparseable: {problem}")
