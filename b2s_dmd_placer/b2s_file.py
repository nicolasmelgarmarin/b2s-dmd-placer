# SPDX-License-Identifier: GPL-3.0-or-later
"""Reading the score view image of a .directb2s and writing the <Displays>
section the Visual Pinball 10.9 B2S plugin reads.

The section written is the one the plugin saves after adding a DMD display to
the score view (third screen) and pressing "Detect position":

    <Displays>
        <DMD Target="ScoreView" X="160" Y="572" W="1600" H="400" GlassRoughness="0.1"/>
    </Displays>

X, Y, W, H are pixels of the score view image (Images/DMDImage), origin at
the top left; GlassRoughness 0.1 is the value the plugin gives a newly added
display. The rest of the file is kept byte for byte: the section is inserted
before the closing </DirectB2SData> tag, or replaces the <DMD> elements of an
existing <Displays> section (other elements of that section are kept, as the
plugin does).
"""

from __future__ import annotations

import base64
import io
import os
import re
import shutil
import xml.etree.ElementTree as ET
from dataclasses import dataclass

import numpy as np
from PIL import Image

from .detect import DEFAULT_ASPECT_RATIO, Rect, luminance, search_dmd_sub_frame

GLASS_ROUGHNESS = "0.1"
BACKUP_SUFFIX = ".bak"
# A found DMD area narrower than this fraction of the image width is taken as a
# false positive (a dark gap of the artwork, not the DMD window)
MIN_WIDTH_FRACTION = 0.5


class B2SError(Exception):
    """A .directb2s can't be processed. 'code' is a message id (see i18n)."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


_DMD_IMAGE_RE = re.compile(rb'<DMDImage\s[^>]*?Value\s*=\s*"([^"]*)"')
_CLOSING_ROOT = b"</DirectB2SData>"
_DISPLAYS_BLOCK_RE = re.compile(rb"<Displays\b[^>]*?(/>|>(.*?)</Displays\s*>)", re.DOTALL)
_DMD_ELEMENT_RE = re.compile(rb"[ \t]*<DMD\b(?:[^>]*?/>|[^>]*?>.*?</DMD\s*>)[ \t]*(?:\r?\n)?", re.DOTALL)
_TARGET_ATTR_RE = re.compile(rb"""\bTarget\s*=\s*(["'])(.*?)\1""", re.DOTALL)


def is_score_view_dmd(element: bytes) -> bool:
    """True for a <DMD> element shown on the score view: as the plugin reads it, Target="ScoreView"
    (any case); without Target, or with another one, it is on the backglass."""
    start_tag = element[:element.find(b">") + 1]
    m = _TARGET_ATTR_RE.search(start_tag)
    return m is not None and m.group(2).lower() == b"scoreview"


_POSITION_ATTR_RE = re.compile(rb"""\b([XYWH])\s*=\s*(["'])\s*(-?\d+)\s*\2""")


def existing_score_view_rect(data: bytes) -> Rect | None:
    """The area of the first score view <DMD> of the <Displays> section of a
    .directb2s, or None when there is none (or it has no valid X, Y, W, H)."""
    block = _DISPLAYS_BLOCK_RE.search(data)
    if block is None or not block.group(2):
        return None
    for m in _DMD_ELEMENT_RE.finditer(block.group(2)):
        element = m.group(0).lstrip()
        if not is_score_view_dmd(element):
            continue
        start_tag = element[:element.find(b">") + 1]
        values = {name.decode(): int(value) for name, _q, value in _POSITION_ATTR_RE.findall(start_tag)}
        if all(k in values for k in "XYWH") and values["W"] > 0 and values["H"] > 0:
            return Rect(values["X"], values["Y"], values["W"], values["H"])
    return None


def _check_encoding(data: bytes) -> None:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        raise B2SError("utf16")
    if data.rfind(_CLOSING_ROOT) < 0:
        raise B2SError("not_b2s")


def extract_dmd_image(data: bytes) -> Image.Image:
    """Decodes the score view image (Images/DMDImage) of a .directb2s."""
    m = _DMD_IMAGE_RE.search(data)
    if m is None or not m.group(1):
        raise B2SError("no_dmd_image")
    # The base64 text is split in lines written as character references
    b64 = re.sub(rb"&#x?[0-9A-Fa-f]+;|\s", b"", m.group(1))
    try:
        image = Image.open(io.BytesIO(base64.b64decode(b64)))
        image.load()
    except Exception as e:
        raise B2SError("bad_image", str(e)) from e
    return image


def image_luminance(image: Image.Image) -> np.ndarray:
    has_alpha = "A" in image.getbands() or "transparency" in image.info
    rgb = np.asarray(image.convert("RGBA" if has_alpha else "RGB"))
    return luminance(rgb)


def detect_dmd_rect(data: bytes, aspect_ratio: float = DEFAULT_ASPECT_RATIO) -> Rect:
    """Runs the plugin's DMD detection on the score view image of a .directb2s."""
    rect = search_dmd_sub_frame(image_luminance(extract_dmd_image(data)), aspect_ratio)
    if rect.empty:
        raise B2SError("not_detected")
    return rect


def _newline(data: bytes) -> bytes:
    return b"\r\n" if b"\r\n" in data[:4096] else b"\n"


def _indent_unit(data: bytes) -> bytes:
    """Indentation of the children of the root element (2 spaces in files
    saved by the B2S designer, 4 in files saved by the plugin)."""
    root = data.find(b"<DirectB2SData")
    m = re.compile(rb"\n([ \t]*)<").search(data, root if root >= 0 else 0)
    return m.group(1) if m else b"  "


def dmd_element(rect: Rect) -> bytes:
    return (f'<DMD Target="ScoreView" X="{rect.x}" Y="{rect.y}" W="{rect.w}" H="{rect.h}" '
            f'GlassRoughness="{GLASS_ROUGHNESS}"/>').encode("ascii")


def apply_displays(data: bytes, rect: Rect) -> bytes:
    """Returns the .directb2s content with a <Displays> section holding one
    score view DMD display at 'rect'."""
    _check_encoding(data)
    nl = _newline(data)
    ind = _indent_unit(data)
    dmd = dmd_element(rect)

    block = _DISPLAYS_BLOCK_RE.search(data)
    if block is not None:
        inner = block.group(2) or b""
        # Only the score view displays are replaced: the backglass ones (and anything else) are kept
        inner = _DMD_ELEMENT_RE.sub(lambda m: b"" if is_score_view_dmd(m.group(0).lstrip()) else m.group(0), inner)
        if inner.strip():
            # Keep the other children of the section, add the display after them
            inner = inner.rstrip(b" \t\r\n") + nl + ind + ind + dmd + nl + ind
        else:
            inner = nl + ind + ind + dmd + nl + ind
        return data[:block.start()] + b"<Displays>" + inner + b"</Displays>" + data[block.end():]

    end = data.rfind(_CLOSING_ROOT)
    line_start = max(data.rfind(b"\n", 0, end) + 1, 0)
    section = ind + b"<Displays>" + nl + ind + ind + dmd + nl + ind + b"</Displays>" + nl
    if data[line_start:end].strip():
        # Closing tag not on its own line: insert inline
        return data[:end] + nl + section + data[end:]
    return data[:line_start] + section + data[line_start:]


def validate(data: bytes, rect: Rect) -> None:
    """Checks that the modified content is well formed XML holding the
    expected display."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise B2SError("invalid_result", str(e)) from e
    dmds = root.findall("Displays/DMD")
    if root.tag != "DirectB2SData" or not any(
            d.get("Target") == "ScoreView" and d.get("X") == str(rect.x) and d.get("Y") == str(rect.y)
            and d.get("W") == str(rect.w) and d.get("H") == str(rect.h) for d in dmds):
        raise B2SError("invalid_result", "display not found after writing")


def write_atomic(path: str, data: bytes) -> None:
    """Writes to a temporary file then renames it over the original, so that a
    failure can't leave a truncated backglass."""
    tmp = path + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def backup_path(path: str) -> str:
    return path + BACKUP_SUFFIX


@dataclass
class ApplyResult:
    path: str
    rect: Rect | None = None
    backup: str | None = None
    error_code: str | None = None
    error_detail: str = ""


@dataclass(frozen=True)
class ManualPosition:
    """A DMD area set by hand in the position editor, with the size of the
    score view image it was set on (so that it is not applied to a backglass
    whose image changed since)."""

    rect: Rect
    image_w: int
    image_h: int


def check_manual_position(image: Image.Image, manual: ManualPosition) -> Rect:
    if (image.width, image.height) != (manual.image_w, manual.image_h):
        raise B2SError("manual_mismatch", f"{manual.image_w}x{manual.image_h} / {image.width}x{image.height}")
    r = manual.rect
    if r.w <= 0 or r.h <= 0 or r.x < 0 or r.y < 0 or r.x + r.w > image.width or r.y + r.h > image.height:
        raise B2SError("manual_mismatch", "outside the image")
    return r


def process_b2s(path: str, aspect_ratio: float = DEFAULT_ASPECT_RATIO, backup: bool = True,
                manual: ManualPosition | None = None) -> ApplyResult:
    """Writes the <Displays> section of a .directb2s, with the manual position
    when given, else with the detected DMD area.
    Never raises: errors are returned in the result. Runs in worker processes.
    An existing backup is never overwritten, so it keeps the original file."""
    result = ApplyResult(path=path)
    try:
        with open(path, "rb") as f:
            data = f.read()
        _check_encoding(data)
        if manual is not None:
            rect = check_manual_position(extract_dmd_image(data), manual)
        else:
            rect = detect_dmd_rect(data, aspect_ratio)
        new_data = apply_displays(data, rect)
        try:
            validate(new_data, rect)
        except B2SError:
            # Tell apart a source that already was malformed
            try:
                ET.fromstring(data)
            except ET.ParseError as e:
                raise B2SError("invalid_source", str(e)) from e
            raise
        if backup:
            bak = backup_path(path)
            if not os.path.exists(bak):
                shutil.copy2(path, bak)
            result.backup = bak
        write_atomic(path, new_data)
        result.rect = rect
    except B2SError as e:
        result.error_code, result.error_detail = e.code, e.detail
    except OSError as e:
        result.error_code, result.error_detail = "io", str(e)
    except Exception as e:  # unexpected: reported, never crashes the batch
        result.error_code, result.error_detail = "unexpected", f"{type(e).__name__}: {e}"
    return result


def load_dmd_image(path: str) -> Image.Image:
    """Reads the score view image of a .directb2s file."""
    with open(path, "rb") as f:
        data = f.read()
    _check_encoding(data)
    return extract_dmd_image(data)


def load_score_view(path: str) -> tuple[Image.Image, Rect | None]:
    """Reads the score view image of a .directb2s, and the area of the score
    view DMD it already has (None when it has none, or it is not inside the image)."""
    with open(path, "rb") as f:
        data = f.read()
    _check_encoding(data)
    image = extract_dmd_image(data)
    r = existing_score_view_rect(data)
    if r is not None and (r.x < 0 or r.y < 0 or r.x + r.w > image.width or r.y + r.h > image.height):
        r = None
    return image, r


def detect_on_image(image: Image.Image, aspect_ratio: float = DEFAULT_ASPECT_RATIO) -> Rect:
    """The plugin's DMD detection on an already decoded score view image."""
    rect = search_dmd_sub_frame(image_luminance(image), aspect_ratio)
    if rect.empty:
        raise B2SError("not_detected")
    return rect


def check_found_width(rect: Rect, image_w: int) -> None:
    """Refuses a found area narrower than half the image (a likely false positive)."""
    if rect.w < image_w * MIN_WIDTH_FRACTION:
        raise B2SError("too_narrow", f"{rect.w} px, image {image_w} px")


@dataclass
class FindResult:
    path: str
    position: ManualPosition | None = None  # the detected area, with the image size
    error_code: str | None = None
    error_detail: str = ""


def find_position(path: str, aspect_ratio: float = DEFAULT_ASPECT_RATIO) -> FindResult:
    """Detects the DMD area of a .directb2s without changing the file (an
    existing <Displays> section is ignored). Never raises: errors are returned
    in the result. Runs in worker processes."""
    result = FindResult(path=path)
    try:
        image = load_dmd_image(path)
        rect = detect_on_image(image, aspect_ratio)
        check_found_width(rect, image.width)
        result.position = ManualPosition(rect, image.width, image.height)
    except B2SError as e:
        result.error_code, result.error_detail = e.code, e.detail
    except OSError as e:
        result.error_code, result.error_detail = "io", str(e)
    except Exception as e:  # unexpected: reported, never crashes the batch
        result.error_code, result.error_detail = "unexpected", f"{type(e).__name__}: {e}"
    return result
