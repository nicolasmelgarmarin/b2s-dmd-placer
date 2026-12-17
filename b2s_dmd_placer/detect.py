# SPDX-License-Identifier: GPL-3.0-or-later
"""DMD area detection on a backglass artwork.

Port of ``Renderer::SearchDmdSubFrame`` from the Visual Pinball B2S plugin
(``plugins/b2s/DMDOverlay/DMDOverlay.cpp``, GPLv3+), the code behind the
"Detect position" action of the plugin's editing page. Porting it keeps the
result identical to what pressing that button inside Visual Pinball saves in
the ``.directb2s`` file.

How it works: it looks for the largest dark rectangle of the image, favoring
wide and horizontally centered ones, with a luminance threshold refined by
bisection over 7 passes (each pass narrows the searched area to the dark
rectangles found by the previous one). The best rectangle is shrunk by a small
padding and fitted to the DMD aspect ratio.

Two implementations are provided:

* :func:`search_dmd_sub_frame_reference`: a line by line transcription of the
  C++ code (a "largest rectangle in a histogram" stack scan per row). It is
  slow in Python (~25 s for a 1920x1080 image) and only kept to check the fast
  one in the tests.
* :func:`search_dmd_sub_frame`: the same computation vectorized with numpy
  (well under a second). For each row, every column popped from the C++ stack
  defines one rectangle; its bounds are the nearest column on the left with a
  height lower or equal, and the nearest one on the right with a lower height.
  Both are computed for the whole image at once with sparse range minimum
  tables, then all rectangles are filtered, fitted and scored together. The
  selected rectangle is the first one, in the C++ evaluation order, reaching
  the best score, exactly as the sequential ``>`` comparison selects it.

All float math is done in float32 like the C++ code.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np

# Number of bisection passes of the luminance threshold (as in the plugin)
SEARCH_PASSES = 7

# Default DMD aspect ratio: 128x32 dots
DEFAULT_ASPECT_RATIO = 4.0

F32 = np.float32


@dataclass(frozen=True)
class Rect:
    """A rectangle in image pixels, origin at the top left."""

    x: int
    y: int
    w: int
    h: int

    @property
    def empty(self) -> bool:
        return self.w == 0 or self.h == 0


class SearchAborted(Exception):
    """Raised when the should_stop callback asks to abort a search."""


def luminance(rgb: np.ndarray) -> np.ndarray:
    """Rec.601 luma of an HxWx3 (or HxWx4, alpha ignored) uint8 image,
    computed in float32 in the same order as the plugin."""
    r = rgb[:, :, 0].astype(F32)
    g = rgb[:, :, 1].astype(F32)
    b = rgb[:, :, 2].astype(F32)
    return (F32(0.299) * r + F32(0.587) * g) + F32(0.114) * b


def _padding(tex_w: int) -> int:
    return (2 * tex_w) // 1920


###############################################################################
# Fast (vectorized) implementation


def _heights(dark: np.ndarray) -> np.ndarray:
    """Per pixel, the number of consecutive dark pixels ending on it in its
    column (the C++ 'heights' array, row after row)."""
    rows = np.arange(dark.shape[0], dtype=np.int32)[:, None]
    last_light = np.maximum.accumulate(np.where(dark, np.int32(-1), rows), axis=0)
    return rows - last_light


def _range_min_tables(h: np.ndarray) -> list[np.ndarray]:
    """tables[k][y, p] = min(h[y, p : p + 2**k])"""
    tables = [h]
    span = 1
    while 2 * span <= h.shape[1]:
        prev = tables[-1]
        tables.append(np.minimum(prev[:, :-span], prev[:, span:]))
        span *= 2
    return tables


def _bounds(h: np.ndarray, rows: np.ndarray, cols: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For the pixels (rows, cols) of the heights array, returns (left, right):
    left: nearest column on the left with a height <= its own (-1 if none),
    right: nearest column on the right with a height < its own (W if none).
    These are the bounds of the rectangle the C++ stack scan pops for it.
    Both are found by binary lifting over range minimum tables."""
    wid = h.shape[1]
    tables = _range_min_tables(h)
    flats = [t.ravel() for t in tables]
    hv = h[rows, cols]
    rows32 = rows.astype(np.int32)

    # Right: extend while every height stays >= own height
    p = cols.astype(np.int32) + 1
    for k in range(len(tables) - 1, -1, -1):
        span = 1 << k
        tw = tables[k].shape[1]
        valid = p + span <= wid
        idx = rows32 * tw + np.minimum(p, tw - 1)
        p = np.where(valid & (flats[k][idx] >= hv), p + span, p)
    right = p

    # Left: extend while every height stays > own height
    p = cols.astype(np.int32)
    for k in range(len(tables) - 1, -1, -1):
        span = 1 << k
        tw = tables[k].shape[1]
        valid = p - span >= 0
        idx = rows32 * tw + np.maximum(p - span, 0)
        p = np.where(valid & (flats[k][idx] > hv), p - span, p)
    left = p - 1
    return left, right


def _score(tex_w: int, x: np.ndarray, w: np.ndarray) -> np.ndarray:
    """The plugin heuristic: large rectangles, favoring horizontally centered
    ones. frame.z / 2 is an integer division in the C++ code."""
    tw = F32(tex_w)
    return (w.astype(F32) / tw - np.abs(F32(0.5) - (x + w // 2).astype(F32) / tw)).astype(F32)


def search_dmd_sub_frame(lum: np.ndarray, aspect_ratio: float = DEFAULT_ASPECT_RATIO,
                         should_stop: Callable[[], bool] | None = None) -> Rect:
    """Returns the detected DMD rectangle (image pixels, origin top left), or
    an empty Rect when nothing suitable was found.

    lum: HxW luminance (0..255) as float32, see luminance().
    aspect_ratio: DMD width / height (4.0 for 128x32, 3.0 for 192x64...).
    should_stop: optional callback polled between passes; when it returns
    True, SearchAborted is raised.
    """
    tex_h, tex_w = lum.shape
    ar = F32(aspect_ratio)
    padding = _padding(tex_w)
    empty_score = _score(tex_w, np.zeros(1, np.int32), np.zeros(1, np.int32))[0]

    lum_min = 0.0
    lum_max = 256.0
    search = (0, 0, tex_w, tex_h)
    best = (0, 0, 0, 0)

    for _ in range(SEARCH_PASSES):
        if should_stop is not None and should_stop():
            raise SearchAborted()
        lum_limit = F32((lum_min + lum_max) * 0.5)
        sx, sy, sw, sh = search

        h = _heights(lum[sy:sy + sh, sx:sx + sw] < lum_limit)
        # Only the pixels high enough can produce a rectangle (np.nonzero
        # enumerates them row after row, the C++ order of the rows)
        rows, cols = np.nonzero(h > 3 * padding)
        left, right = _bounds(h, rows, cols)
        width = right - left - 1
        wide = width > 6 * padding
        rows, cols, left, right, width = rows[wide], cols[wide], left[wide], right[wide], width[wide]

        sub = None
        if rows.size:
            ch = h[rows, cols]
            cw = width
            ux = sx + left + 1
            uy = sy + rows - ch + 1
            # Next pass' search area: union of all the rectangles, selected or not
            nx0, ny0 = int(ux.min()), int(uy.min())
            search_next = (nx0, ny0, int((ux + cw).max()) - nx0, int((uy + ch).max()) - ny0)

            # Add some padding and fit to the searched aspect ratio
            fx = ux + padding
            fy = uy + padding
            fw = cw - 2 * padding
            fh = ch - 2 * padding
            wider = (fw.astype(F32) / fh.astype(F32)) > ar
            nw = (fh.astype(F32) * ar).astype(np.int64)
            nh = (fw.astype(F32) / ar).astype(np.int64)
            fx = np.where(wider, fx + (fw - nw) // 2, fx)
            fy = np.where(wider, fy, fy + (fh - nh) // 2)
            fw2 = np.where(wider, nw, fw)
            fh2 = np.where(wider, fh, nh)

            # Selected area must be large enough (at least 1/3 of the image width)
            # and beat the empty frame score, as the C++ strict '>' requires
            score = _score(tex_w, fx, fw2)
            ok = (3 * fw2 >= tex_w) & (score > empty_score)
            if ok.any():
                top = score[ok].max()
                tied = np.nonzero(ok & (score == top))[0]
                # C++ evaluation order: row, then pop column (right), then the
                # stack top first (higher column first)
                order = np.lexsort((-cols[tied], right[tied], rows[tied]))
                i = tied[order[0]]
                sub = (int(fx[i]), int(fy[i]), int(fw2[i]), int(fh2[i]))

        if sub is not None and sub[3] > 0:
            lum_max = float(lum_limit)
            best = sub
            search = search_next
        else:
            lum_min = float(lum_limit)

    return Rect(*best)


###############################################################################
# Reference implementation (line by line transcription of the C++ code)


def search_dmd_sub_frame_reference(lum: np.ndarray, aspect_ratio: float = DEFAULT_ASPECT_RATIO) -> Rect:
    """Slow, literal transcription of the C++ code; see module doc."""
    tex_h, tex_w = lum.shape
    ar = F32(aspect_ratio)
    padding = _padding(tex_w)
    tw = F32(tex_w)

    def score(x: int, w: int) -> F32:
        return F32(w) / tw - abs(F32(0.5) - F32(x + w // 2) / tw)

    lum_min = 0.0
    lum_max = 256.0
    sx, sy, sw, sh = 0, 0, tex_w, tex_h
    best = (0, 0, 0, 0)
    for _ in range(SEARCH_PASSES):
        lum_limit = F32((lum_min + lum_max) * 0.5)
        sub = (0, 0, 0, 0)
        ssub = (0, 0, 0, 0)
        heights = [0] * tex_w
        for y in range(sy, sy + sh):
            for x in range(sx, sx + sw):
                heights[x] = heights[x] + 1 if lum[y, x] < lum_limit else 0
            st: list[int] = []
            for x in range(sx, sx + sw + 1):
                while st and (x == sx + sw or heights[st[-1]] > heights[x]):
                    height = heights[st.pop()]
                    width = (x - sx) if not st else (x - st[-1] - 1)
                    if width > 6 * padding and height > 3 * padding:
                        ux = sx if not st else st[-1] + 1
                        uy = y - height + 1
                        if ssub[2] == 0:
                            ssub = (ux, uy, width, height)
                        else:
                            nx = min(ssub[0], ux)
                            ny = min(ssub[1], uy)
                            ssub = (nx, ny, max(ssub[0] + ssub[2], ux + width) - nx, max(ssub[1] + ssub[3], uy + height) - ny)
                        fx, fy, fw, fh = ux + padding, uy + padding, width - 2 * padding, height - 2 * padding
                        if F32(fw) / F32(fh) > ar:
                            w = int(F32(fh) * ar)
                            fx += (fw - w) // 2
                            fw = w
                        else:
                            h = int(F32(fw) / ar)
                            fy += (fh - h) // 2
                            fh = h
                        if 3 * fw >= tex_w and score(fx, fw) > score(sub[0], sub[2]):
                            sub = (fx, fy, fw, fh)
                if x < sx + sw:
                    st.append(x)
        if sub[3] > 0:
            lum_max = float(lum_limit)
            best = sub
            sx, sy, sw, sh = ssub
        else:
            lum_min = float(lum_limit)
    return Rect(*best)
