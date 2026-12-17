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
    # table rows: background, foreground
    row_normal: str
    row_checked: str
    row_displays: str
    row_disabled: str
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


LIGHT = Palette(
    mode="light", bg="#fafafa", fg="#1c1c1c", muted="#6b6b6b", accent="#005fb8",
    row_normal="#ffffff", row_checked="#dcf3e3", row_displays="#fde2e4", row_disabled="#f2f2f2",
    fg_disabled="#9e9e9e",
    mark_checked="#2da44e", mark_displays="#d1242f", mark_normal="#8c8c8c", mark_disabled="#c4c4c4",
    canvas_bg="#e9e9e9", ok="#1a7f37", warn="#b35c00", error="#c42b1c",
)

DARK = Palette(
    mode="dark", bg="#1c1c1c", fg="#fafafa", muted="#9d9d9d", accent="#57c8ff",
    row_normal="#1c1c1c", row_checked="#1d3a28", row_displays="#45232a", row_disabled="#232323",
    fg_disabled="#6a6a6a",
    mark_checked="#3fb950", mark_displays="#f85149", mark_normal="#8b8b8b", mark_disabled="#4a4a4a",
    canvas_bg="#141414", ok="#3fb950", warn="#e3a23b", error="#ff6b5e",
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
        # Repaint the frame now (SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_FRAMECHANGED | SWP_NOACTIVATE)
        ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x1 | 0x2 | 0x4 | 0x20 | 0x10)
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
        except (tk.TclError, RuntimeError, TypeError):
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
    style.configure("Treeview.Heading", font=strong)
    return p
