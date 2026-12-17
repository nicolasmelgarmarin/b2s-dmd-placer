# SPDX-License-Identifier: GPL-3.0-or-later
"""Builders of synthetic test files."""

from __future__ import annotations

import base64
import io

import numpy as np
from PIL import Image


def png_bytes(width: int, height: int, dark_rects=(), background=(200, 180, 160), mode="RGB") -> bytes:
    """A bright image with dark (near black) rectangles (x, y, w, h)."""
    img = np.zeros((height, width, 3), dtype=np.uint8)
    img[:, :] = background
    for x, y, w, h in dark_rects:
        img[y:y + h, x:x + w] = (8, 8, 8)
    image = Image.fromarray(img).convert(mode)
    out = io.BytesIO()
    image.save(out, format="PNG")
    return out.getvalue()


def b64_attr(data: bytes) -> str:
    """Base64 split in 76 char lines joined by CR LF character references,
    as the B2S designer writes the images."""
    text = base64.encodebytes(data).decode("ascii").replace("\n", "\r\n").rstrip("\r\n")
    return text.replace("\r\n", "&#xD;&#xA;")


def directb2s(dmd_png: bytes | None, nl: str = "\r\n", indent: str = "  ", displays: str | None = None) -> bytes:
    """A minimal .directb2s, written as the B2S designer writes it."""
    i = indent
    lines = [
        '<DirectB2SData Version="1.2">',
        f'{i}<Name Value="TEST" />',
        f'{i}<TableType Value="4" />',
        f'{i}<DMDType Value="0" />',
        f'{i}<Illumination />',
        f'{i}<Images>',
        f'{i}{i}<ThumbnailImage Value="{b64_attr(b"thumb")}" />',
        f'{i}{i}<BackglassImage Value="{b64_attr(b"backglass")}" />',
    ]
    if dmd_png is not None:
        lines.append(f'{i}{i}<DMDImage Value="{b64_attr(dmd_png)}" />')
    lines.append(f"{i}</Images>")
    if displays is not None:
        lines.append(displays)
    lines.append("</DirectB2SData>")
    return (nl.join(lines) + nl).encode("utf-8")
