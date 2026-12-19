# SPDX-License-Identifier: GPL-3.0-or-later
"""Look and feel: Sun Valley (Windows 11 Fluent) ttk theme in light or dark
mode, with the application's own colors, fonts and styles on top."""

from __future__ import annotations

import sys
import tkinter as tk
from dataclasses import dataclass
from tkinter import font as tkfont
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

try:
    import sv_ttk
except ImportError:  # still usable with the default ttk theme
    sv_ttk = None

THEMES = ("system", "light", "dark")


@dataclass(frozen=True)
class Palette:
    mode: str
    bg: str               # window background
    fg: str
    muted: str            # secondary text
    accent: str
    table: str            # table (list) background
    border: str           # border of the table and the settings card
    # table rows: background, foreground
    row_normal: str
    row_checked: str
    row_displays: str
    row_disabled: str
    row_selected: str
    fg_disabled: str
    # legend swatch borders (stronger version of the row colors)
    mark_checked: str
    mark_displays: str
    mark_normal: str
    mark_disabled: str
    # position editor
    canvas_bg: str
    ok: str               # "manual position" state
    warn: str             # "modified, not saved" state
    error: str


# Grey window, white table (light) / dark grey window, lighter table (dark):
# the zones stand out from each other, as in classic Windows dialogs
LIGHT = Palette(
    mode="light", bg="#ebebeb", fg="#1c1c1c", muted="#5f5f5f", accent="#005fb8",
    table="#ffffff", border="#cfcfcf",
    row_normal="#ffffff", row_checked="#c2e5cb", row_displays="#f6c6cc", row_disabled="#e1e1e1", row_selected="#99c9f0",
    fg_disabled="#888888",
    mark_checked="#2a9446", mark_displays="#c9303c", mark_normal="#8c8c8c", mark_disabled="#a8a8a8",
    canvas_bg="#dcdcdc", ok="#1a7f37", warn="#b35c00", error="#c42b1c",
)

DARK = Palette(
    mode="dark", bg="#1f1f1f", fg="#fafafa", muted="#a3a3a3", accent="#57c8ff",
    table="#2b2b2b", border="#3d3d3d",
    row_normal="#2b2b2b", row_checked="#264d33", row_displays="#5c2b33", row_disabled="#242424", row_selected="#1f5a8f",
    fg_disabled="#737373",
    mark_checked="#3fb950", mark_displays="#f85149", mark_normal="#9a9a9a", mark_disabled="#555555",
    canvas_bg="#151515", ok="#3fb950", warn="#e3a23b", error="#ff6b5e",
)

_current = LIGHT


def current() -> Palette:
    return _current


def system_mode() -> str:
    """'light' or 'dark', from the Windows apps setting (light elsewhere)."""
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if value else "dark"
        except OSError:
            pass
    return "light"


def resolve(preference: str) -> str:
    return preference if preference in ("light", "dark") else system_mode()


# Fonts ------------------------------------------------------------------------

def _fix_fonts(root: tk.Misc) -> None:
    """The theme asks for Segoe UI Variable (Windows 11): on systems without
    it, use Segoe UI or the default font instead of a random fallback."""
    families = set(tkfont.families(root))
    if "Segoe UI Variable Text" in families:
        return
    if "Segoe UI" in families:
        regular, strong = "Segoe UI", ("Segoe UI Semibold" if "Segoe UI Semibold" in families else "Segoe UI")
        strong_weight = "normal" if strong != "Segoe UI" else "bold"
    else:
        regular = strong = tkfont.nametofont("TkDefaultFont", root).actual("family")
        strong_weight = "bold"
    for name, strong_font in (("SunValleyCaptionFont", False), ("SunValleyBodyFont", False),
                              ("SunValleyBodyStrongFont", True), ("SunValleyBodyLargeFont", False),
                              ("SunValleySubtitleFont", True), ("SunValleyTitleFont", True),
                              ("SunValleyTitleLargeFont", True), ("SunValleyDisplayFont", True)):
        try:
            f = tkfont.nametofont(name, root)
        except tk.TclError:
            continue
        f.configure(family=strong if strong_font else regular, weight=strong_weight if strong_font else "normal")


def font(root: tk.Misc, name: str) -> str:
    """Name of a theme font, or the default font without the theme."""
    try:
        tkfont.nametofont(name, root)
        return name
    except tk.TclError:
        return "TkDefaultFont"


# Window title bar -------------------------------------------------------------

def style_title_bar(window: tk.Misc, mode: str) -> None:
    """Dark or light title bar on Windows 10 (20H1+) and 11."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        value = ctypes.c_int(1 if mode == "dark" else 0)
        for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (and its pre-20H1 id)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value),
                                                          ctypes.sizeof(value)) == 0:
                break
        # Repaint the title bar now: toggling WM_NCACTIVATE redraws it (Windows 10
        # otherwise keeps the old color until the window is activated again)
        user32 = ctypes.windll.user32
        active = user32.GetForegroundWindow() == hwnd
        user32.SendMessageW(hwnd, 0x86, 0 if active else 1, 0)
        user32.SendMessageW(hwnd, 0x86, 1 if active else 0, 0)
    except Exception:
        pass


# Images -----------------------------------------------------------------------

def swatch(fill: str, border: str, size: int = 14) -> ImageTk.PhotoImage:
    """A small rounded color sample with a transparent background."""
    scale = 4  # drawn bigger, then reduced: smooth edges
    img = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle((scale, scale, size * scale - scale, size * scale - scale),
                                          radius=4 * scale, fill=fill, outline=border, width=2 * scale)
    return ImageTk.PhotoImage(img.resize((size, size), Image.LANCZOS))


# Zones --------------------------------------------------------------------------

def _hex(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def _recolor_theme(root: tk.Tk, mode: str, p: Palette) -> None:
    """Sun Valley draws its widgets with images whose corners and flat parts
    have the theme background baked in: to use another window background,
    repaint those pixels in the images, then the background colors."""
    import os
    import re

    import numpy as np

    ns = f"ttk::theme::sv_{mode}"
    done = getattr(root, "_b2s_recolored", {})
    if done.get(mode) == p.bg:
        return
    # The images are always repainted from the original sprite sheet, whose
    # background is the theme's original one
    originals = getattr(root, "_b2s_original_bg", {})
    original = originals.setdefault(mode, root.tk.eval(f"set {ns}::colors(-bg)"))
    root._b2s_original_bg = originals
    folder = os.path.join(os.path.dirname(sv_ttk.__file__), "theme")
    with open(os.path.join(folder, f"sprites_{mode}.tcl"), encoding="utf-8") as f:
        sprites = re.findall(r"^\s*([\w-]+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)", f.read(), re.M)
    sheet = np.array(Image.open(os.path.join(folder, f"spritesheet_{mode}.png")).convert("RGBA"))
    mask = np.all(sheet[:, :, :3] == np.array(_hex(original), dtype=sheet.dtype), axis=2) & (sheet[:, :, 3] == 255)
    sheet[mask, :3] = _hex(p.bg)
    sheets = getattr(root, "_b2s_sheets", {})
    sheets[mode] = (Image.fromarray(sheet), {name: tuple(map(int, rest)) for name, *rest in sprites})
    root._b2s_sheets = sheets
    photo = ImageTk.PhotoImage(sheets[mode][0], master=root)
    for name, x, y, w, h in sprites:
        x, y, w, h = int(x), int(y), int(w), int(h)
        image = root.tk.eval(f"set {ns}::I({name})")
        root.tk.call(image, "copy", str(photo), "-from", x, y, x + w, y + h, "-to", 0, 0)
    root.tk.eval(f"set {ns}::colors(-bg) {p.bg}")
    root.tk.call("configure_colors")  # "." styles and tk palette with the new background
    done[mode] = p.bg
    root._b2s_recolored = done


def _panel_image(fill: str, border: str, outside: str, size: int = 256, radius: int = 6) -> Image.Image:
    # Big on purpose: Tk tiles the middle of an image element to fill the
    # widget, and a small image means thousands of tiles on every redraw
    # (the elements are created with -width 0 -height 0: no minimum size)
    scale = 4
    img = Image.new("RGBA", (size * scale, size * scale), outside)
    ImageDraw.Draw(img).rounded_rectangle((0, 0, size * scale - 1, size * scale - 1), radius=radius * scale,
                                          fill=fill, outline=border, width=scale)
    return img.resize((size, size), Image.LANCZOS)


_images: dict = {}  # keep the element images alive


def _nine_slice(img: Image.Image, border: int, width: int, height: int) -> Image.Image:
    """Enlarges an image keeping its borders (corners as they are, edges and
    middle stretched)."""
    w, h, b = img.width, img.height, border
    out = Image.new("RGBA", (width, height))
    xs = ((0, b, 0, b), (b, w - b, b, width - b), (w - b, w, width - b, width))
    ys = ((0, b, 0, b), (b, h - b, b, height - b), (h - b, h, height - b, height))
    for sx0, sx1, dx0, dx1 in xs:
        for sy0, sy1, dy0, dy1 in ys:
            part = img.crop((sx0, sy0, sx1, sy1)).resize((dx1 - dx0, dy1 - dy0), Image.NEAREST)
            out.paste(part, (dx0, dy0))
    return out


def _big_headings(root: tk.Tk, mode: str) -> None:
    """Column headings with big images: the theme's 22 px ones are tiled
    hundreds of times on every redraw of the table, which makes scrolling
    slow. Same look, a few tiles."""
    sheet, sprites = getattr(root, "_b2s_sheets", {}).get(mode, (None, None))
    if sheet is None or "BigHeading.cell" in root.tk.call("ttk::style", "element", "names"):
        return
    names = []
    for state in ("rest", "pressed", "hover"):
        x, y, w, h = sprites[f"heading-{state}"]
        big = _nine_slice(sheet.crop((x, y, x + w, y + h)), 5, 1024, 96)
        photo = ImageTk.PhotoImage(big, master=root)
        _images[(mode, f"heading-{state}")] = photo
        names.append(str(photo))
    root.tk.call("ttk::style", "element", "create", "BigHeading.cell", "image",
                 (names[0], "pressed", names[1], "active", names[2]),
                 "-border", 5, "-padding", 14, "-sticky", "nsew", "-width", 0, "-height", 0)
    for layout in ("Heading", "Treeview.Heading"):
        root.tk.eval(f"ttk::style layout {layout} [string map {{Treeheading.cell BigHeading.cell}} "
                     f"[ttk::style layout {layout}]]")


def _zones(root: tk.Tk, style: ttk.Style, p: Palette) -> None:
    """Bordered panel behind the table, stronger border around the settings card."""
    theme_name = style.theme_use()
    existing = root.tk.call("ttk::style", "element", "names")
    for element, fill in (("Panel.field", p.table), ("Zone.field", p.bg)):
        if element in existing:
            continue
        photo = ImageTk.PhotoImage(_panel_image(fill, p.border, p.bg), master=root)
        _images[(theme_name, element)] = photo
        root.tk.call("ttk::style", "element", "create", element, "image", str(photo),
                     "-border", 6, "-padding", 4, "-sticky", "nsew", "-width", 0, "-height", 0)
    # Same layouts, with the new field elements (done in Tcl to keep the layout lists intact)
    for name, old, new in (("Treeview", "Treeview.field", "Panel.field"), ("Card.TFrame", "Card.field", "Zone.field")):
        root.tk.eval(f"ttk::style layout {name} [string map {{{old} {new}}} [ttk::style layout {name}]]")
    style.configure("Card.TFrame", padding=4)
    style.configure("Treeview", background=p.table, fieldbackground=p.table)


# Applying ---------------------------------------------------------------------

def apply(root: tk.Tk, preference: str) -> Palette:
    """Sets the light or dark theme ('system' follows Windows) and the
    application's styles. Returns the palette in use."""
    global _current
    mode = resolve(preference)
    _current = DARK if mode == "dark" else LIGHT
    style = ttk.Style(root)
    if sv_ttk is not None:
        try:
            sv_ttk.set_theme(mode, root)
            _fix_fonts(root)
            _recolor_theme(root, mode, _current)
            _zones(root, style, _current)
            _big_headings(root, mode)
        except (tk.TclError, RuntimeError, TypeError, OSError):
            pass
    p = _current
    root.configure(background=p.bg)

    caption = font(root, "SunValleyCaptionFont")
    body = font(root, "SunValleyBodyFont")
    strong = font(root, "SunValleyBodyStrongFont")
    title = font(root, "SunValleyTitleFont")
    subtitle = font(root, "SunValleySubtitleFont")

    style.configure("Title.TLabel", font=title)
    style.configure("Subtitle.TLabel", font=subtitle)
    style.configure("Section.TLabel", font=strong)
    style.configure("Muted.TLabel", foreground=p.muted, font=caption)
    style.configure("Body.TLabel", font=body)
    style.configure("StatValue.TLabel", font=subtitle)
    style.configure("StatValueAccent.TLabel", font=subtitle, foreground=p.accent)
    style.configure("StatCaption.TLabel", foreground=p.muted, font=caption)
    style.configure("Info.TLabel", font=body)
    for name, color in (("Ok", p.ok), ("Warn", p.warn), ("Error", p.error)):
        style.configure(f"{name}.TLabel", foreground=color, font=strong)

    # Roomier table rows and headings
    linespace = tkfont.nametofont(body, root).metrics("linespace") if body != "TkDefaultFont" else 16
    style.configure("Treeview", rowheight=linespace + 14)
    # Selected row: blue, distinct from every row color (the theme's grey is the disabled one)
    style.map("Treeview", background=[("selected", p.row_selected)], foreground=[("selected", p.fg)])
    style.configure("Treeview.Heading", font=strong, padding=(8, 0, 0, 0))  # text off the column separator
    style.configure("Legend.TLabel", font=body)
    style.configure("Empty.TLabel", font=body, foreground=p.muted, background=p.table)
    return p
