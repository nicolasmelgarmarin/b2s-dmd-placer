# SPDX-License-Identifier: GPL-3.0-or-later
"""Draws the application icon: a dot matrix display showing "B2S" in amber dots.
Writes b2s_dmd_placer/assets/icon.png and icon.ico."""
import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(HERE, "b2s_dmd_placer", "assets")

# 3x5 glyphs
GLYPHS = {
    "B": ["110", "101", "110", "101", "110"],
    "2": ["111", "001", "111", "100", "111"],
    "S": ["111", "100", "111", "001", "111"],
}


def draw(size: int = 1024) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = size * 0.06
    d.rounded_rectangle((pad, pad, size - pad, size - pad), radius=size * 0.2, fill=(24, 26, 32, 255),
                        outline=(87, 200, 255, 255), width=int(size * 0.035))
    cols, rows = 11, 7          # text 3+1+3+1+3 = 11 wide, 5 high + 1 margin row each side
    area = size - 2 * pad - size * 0.16
    cell = area / cols
    x0 = (size - cell * cols) / 2
    y0 = (size - cell * rows) / 2
    lit = set()
    for i, ch in enumerate("B2S"):
        for r, line in enumerate(GLYPHS[ch]):
            for c, v in enumerate(line):
                if v == "1":
                    lit.add((i * 4 + c, r + 1))
    for r in range(rows):
        for c in range(cols):
            cx, cy = x0 + (c + 0.5) * cell, y0 + (r + 0.5) * cell
            rad = cell * 0.36
            color = (255, 160, 40, 255) if (c, r) in lit else (60, 48, 36, 255)
            d.ellipse((cx - rad, cy - rad, cx + rad, cy + rad), fill=color)
    return img


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    big = draw()
    big.resize((256, 256), Image.LANCZOS).save(os.path.join(OUT, "icon.png"))
    big.save(os.path.join(OUT, "icon.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("written", OUT)
