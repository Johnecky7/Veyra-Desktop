#!/usr/bin/env python3
"""Build Veyra's multi-size Xcursor binaries from the bundled SVG artwork.

Build-time dependencies: cairosvg and Pillow. Neither dependency is needed by
Veyra users because the generated Xcursor files are shipped in the release.
"""
from __future__ import annotations

import io
import struct
from pathlib import Path

import cairosvg
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets" / "cursors"
DEST = SOURCE / "compiled"
MAGIC = 0x72756358
FILE_VERSION = 0x00010000
IMAGE_TYPE = 0xFFFD0002
SIZES = (24, 32, 48, 64)

# Hotspots are specified in the original 64x64 SVG coordinate space.
HOTSPOTS = {
    "arrow": (6, 5), "hand": (30, 8), "text": (32, 16),
    "wait": (32, 32), "progress": (6, 5), "help": (6, 5),
    "crosshair": (32, 32), "move": (32, 32),
    "not-allowed": (32, 32), "resize-h": (32, 32),
    "resize-v": (32, 32), "resize-diag": (32, 32),
    "zoom-in": (22, 22), "zoom-out": (22, 22),
}


def encode_shape(svg_path: Path, shape: str) -> bytes:
    hot_x_64, hot_y_64 = HOTSPOTS[shape]
    images: list[tuple[int, bytes]] = []
    for size in SIZES:
        rendered = cairosvg.svg2png(
            url=str(svg_path), output_width=size, output_height=size,
        )
        image = Image.open(io.BytesIO(rendered)).convert("RGBA")
        pixels = bytearray()
        raw = image.tobytes()
        for index in range(0, len(raw), 4):
            red, green, blue, alpha = raw[index:index + 4]
            argb = (alpha << 24) | (red << 16) | (green << 8) | blue
            pixels.extend(struct.pack("<I", argb))
        hot_x = min(size - 1, round(hot_x_64 * size / 64))
        hot_y = min(size - 1, round(hot_y_64 * size / 64))
        chunk = struct.pack(
            "<9I", 36, IMAGE_TYPE, size, 1, size, size,
            hot_x, hot_y, 0,
        ) + pixels
        images.append((size, chunk))

    toc_end = 16 + len(images) * 12
    offset = toc_end
    toc = bytearray()
    chunks = bytearray()
    for size, chunk in images:
        toc.extend(struct.pack("<3I", IMAGE_TYPE, size, offset))
        chunks.extend(chunk)
        offset += len(chunk)
    return struct.pack("<4I", MAGIC, 16, FILE_VERSION, len(images)) + toc + chunks


def main() -> int:
    for color in ("black", "white"):
        output = DEST / color
        output.mkdir(parents=True, exist_ok=True)
        for shape in HOTSPOTS:
            source = SOURCE / f"{shape}-{color}.svg"
            if not source.is_file():
                raise SystemExit(f"Missing source artwork: {source}")
            target = output / shape
            target.write_bytes(encode_shape(source, shape))
            print(f"Built {target.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
