# SPDX-License-Identifier: GPL-3.0-or-later
"""Position editor: shows the score view image of a backglass with its DMD
area, which can be moved and resized with the mouse, then saved as a manual
position (used instead of the automatic one). Saving an untouched automatic
position keeps it automatic (only checks the table).

A table shows the position it already has: its manual one, else the one found
by "Find DMD positions", else the score view DMD the directb2s already has.
Nothing is calculated when a table is shown: "Calculate automatic position"
runs the detection on demand.

Previous / Next go through the tables of the main list (in its order and
with its filter) without closing the window; the next table is read in
advance."""

from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from dataclasses import dataclass
from tkinter import messagebox, ttk
from typing import Protocol

from PIL import Image, ImageTk

from .b2s_file import B2SError, ManualPosition, check_found_width, detect_on_image, load_score_view
from .detect import Rect
from . import theme
from .strings import error_text, t

MIN_SIZE = 8           # smallest rectangle, image pixels
HANDLE = 5             # handle half size, canvas pixels
GRAB = 8               # grab tolerance around handles and edges, canvas pixels
RED = "#ff2a2a"
BLUE = "#3aa0ff"

# Cursor per drag mode
CURSORS = {
    "move": "fleur", "n": "sb_v_double_arrow", "s": "sb_v_double_arrow", "e": "sb_h_double_arrow",
    "w": "sb_h_double_arrow", "nw": "size_nw_se", "se": "size_nw_se", "ne": "size_ne_sw", "sw": "size_ne_sw",
}


def clamp_rect(r: Rect, iw: int, ih: int) -> Rect:
    """Keeps a rectangle inside the image, with a minimum size."""
    w = max(MIN_SIZE, min(r.w, iw))
    h = max(MIN_SIZE, min(r.h, ih))
    x = max(0, min(r.x, iw - w))
    y = max(0, min(r.y, ih - h))
    return Rect(x, y, w, h)


def drag_rect(start: Rect, mode: str, dx: int, dy: int, iw: int, ih: int, ratio: float | None = None) -> Rect:
    """The rectangle after dragging by (dx, dy) image pixels, in a mode among
    'move' or the handles 'n', 's', 'e', 'w', 'ne', 'nw', 'se', 'sw'. With a
    ratio (width / height), resizing keeps it, anchored on the opposite side."""
    if mode == "move":
        return Rect(max(0, min(start.x + dx, iw - start.w)), max(0, min(start.y + dy, ih - start.h)), start.w, start.h)
    left, top, right, bottom = start.x, start.y, start.x + start.w, start.y + start.h
    if "w" in mode:
        left = max(0, min(left + dx, right - MIN_SIZE))
    if "e" in mode:
        right = min(iw, max(right + dx, left + MIN_SIZE))
    if "n" in mode:
        top = max(0, min(top + dy, bottom - MIN_SIZE))
    if "s" in mode:
        bottom = min(ih, max(bottom + dy, top + MIN_SIZE))
    if ratio:
        w, h = right - left, bottom - top
        if mode in ("n", "s"):
            w = round(h * ratio)
        else:
            h = round(w / ratio)
        # Fit in the image, keeping the ratio
        max_w = right if "w" in mode else iw - left
        max_h = bottom if "n" in mode else ih - top
        if mode in ("n", "s"):
            max_w = iw  # centered horizontally below
        if w > max_w:
            w, h = max_w, round(max_w / ratio)
        if h > max_h:
            h, w = max_h, round(max_h * ratio)
        w, h = max(MIN_SIZE, w), max(MIN_SIZE, h)
        if mode in ("n", "s"):
            center = (start.x * 2 + start.w) / 2
            left = int(round(center - w / 2))
            left = max(0, min(left, iw - w))
            right = left + w
        elif "w" in mode:
            left = right - w
        else:
            right = left + w
        if "n" in mode:
            top = bottom - h
        else:
            bottom = top + h
    return clamp_rect(Rect(left, top, right - left, bottom - top), iw, ih)


def _work_area(window: tk.Misc) -> tuple[int, int, int, int] | None:
    """Work area (without the taskbar) of the monitor showing a window, on Windows."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                        ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]

        user32 = ctypes.windll.user32
        user32.MonitorFromWindow.restype = wintypes.HMONITOR
        user32.MonitorFromWindow.argtypes = (wintypes.HWND, wintypes.DWORD)
        hwnd = user32.GetParent(window.winfo_id())
        monitor = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
            return None
        r = info.rcWork
        return r.left, r.top, r.right, r.bottom
    except Exception:
        return None


def fit_ratio(r: Rect, ratio: float, iw: int, ih: int) -> Rect:
    """The biggest rectangle with the ratio (width / height) inside r, centered
    on it (as the automatic detection does)."""
    if r.w / r.h > ratio:   # too wide: narrower
        w, h = round(r.h * ratio), r.h
    else:                   # too tall: lower
        w, h = r.w, round(r.w / ratio)
    w, h = max(MIN_SIZE, w), max(MIN_SIZE, h)
    return clamp_rect(Rect(r.x + (r.w - w) // 2, r.y + (r.h - h) // 2, w, h), iw, ih)


def resize_keep_ratio(r: Rect, w: int | None, h: int | None, ratio: float, iw: int, ih: int) -> Rect:
    """r with a new width (or height), the other side following the ratio;
    same top left corner, reduced if it doesn't fit in the image."""
    if w is not None:
        h = round(w / ratio)
    else:
        w = round(h * ratio)
    if w > iw:
        w, h = iw, round(iw / ratio)
    if h > ih:
        w, h = round(ih * ratio), ih
    return clamp_rect(Rect(r.x, r.y, max(MIN_SIZE, w), max(MIN_SIZE, h)), iw, ih)


@dataclass
class EditorTable:
    """One table as the editor needs it (given by the navigator)."""
    key: str                         # the table's id in the main list
    name: str
    b2s_path: str
    manual: ManualPosition | None    # its manual position, if any
    found: ManualPosition | None     # its found (automatic) position, if any
    checked: bool
    index: int                       # 1-based position among the tables to review, 0 = not among them
    count: int                       # number of tables to review


class Navigator(Protocol):
    """What the editor asks the main window (all calls from the UI thread)."""
    def table(self, key: str) -> EditorTable | None: ...
    def step(self, key: str, delta: int) -> str | None: ...
    def aspect_ratio(self) -> float: ...
    def save_manual(self, key: str, position: ManualPosition) -> None: ...
    def save_auto(self, key: str, position: ManualPosition) -> None: ...
    def reset_manual(self, key: str) -> None: ...
    def remove(self, key: str) -> None: ...
    def shown(self, key: str) -> None: ...
    def closed(self) -> None: ...


@dataclass
class _Loaded:
    """The score view of a table, read by a loading thread."""
    path: str
    image: Image.Image | None = None
    existing: Rect | None = None      # score view DMD already in the directb2s
    error: str = ""


def _load_table(path: str) -> _Loaded:
    """Runs in a loading thread: reads the image and the DMD already in the file. Never raises."""
    res = _Loaded(path)
    try:
        res.image, res.existing = load_score_view(path)
    except B2SError as e:
        res.error = error_text(e.code, e.detail)
    except Exception as e:  # noqa: BLE001 - shown to the user
        res.error = f"{type(e).__name__}: {e}"
    return res


def _calculate(image: Image.Image, aspect: float) -> tuple[Rect | None, Rect | None]:
    """Runs in a thread: the detection. Returns (area, None), or (None, the area found when
    it is narrower than half the image), or (None, None) when nothing is found."""
    rect = None
    try:
        rect = detect_on_image(image, aspect)
        check_found_width(rect, image.width)
        return rect, None
    except B2SError as e:
        return None, (rect if e.code == "too_narrow" else None)
    except Exception:  # noqa: BLE001 - detection is only a suggestion here
        return None, None


class PositionEditor:
    CACHE_SIZE = 4

    def __init__(self, parent: tk.Misc, nav: Navigator, key: str):
        self.parent = parent
        self.nav = nav
        self.table: EditorTable | None = None
        self.image: Image.Image | None = None
        self.loaded: _Loaded | None = None
        self.saved: ManualPosition | None = None   # the table's manual position, if any
        self.found: ManualPosition | None = None   # the table's found position, if any
        self.detected: Rect | None = None   # the automatic position, if known (see auto_source)
        self.auto_source = ""               # found, file or calculated
        self.calculating = False
        self.pending_auto = False           # calculated now, not saved yet
        self.rect: Rect | None = None   # current rectangle (image pixels)
        self.modified = False
        self.removed = False            # "Remove DMD" pressed (and maybe saved)
        self.saved_mismatch = False     # the saved position doesn't fit the image
        self.scale = 1.0
        self.offset = (0, 0)            # image position in the canvas
        self.drag: tuple[str, int, int, Rect] | None = None
        self._updating_fields = False
        self._placed = False            # the window was placed once: it doesn't move afterwards
        self._direction = 1             # last navigation direction, for preloading
        self._cache: dict[str, _Loaded] = {}
        self._loading: set[str] = set()
        self._shown = False             # hidden until the first image (or error) is ready

        self.win = tk.Toplevel(parent)
        self.win.withdraw()  # shown centered once the first image is ready
        self.win.transient(parent.winfo_toplevel())
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.columnconfigure(0, weight=1)
        self.win.rowconfigure(0, weight=1)

        body = ttk.Frame(self.win, padding=(18, 14, 18, 14))
        body.grid(row=0, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)

        header = ttk.Frame(body)
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text=t("editor_heading"), style="Subtitle.TLabel").grid(row=0, column=0, sticky="w")
        self.name_label = ttk.Label(header, style="Muted.TLabel")
        self.name_label.grid(row=1, column=0, sticky="w")
        self.counter_label = ttk.Label(header, style="Section.TLabel")
        self.counter_label.grid(row=0, column=1, sticky="e")
        self.check_label = ttk.Label(header)
        self.check_label.grid(row=1, column=1, sticky="e")

        self.message = ttk.Label(body, text=t("editor_loading"), style="Info.TLabel", wraplength=1000)
        self.message.grid(row=1, column=0, sticky="w", pady=(10, 8))
        self.canvas = tk.Canvas(body, width=640, height=200, highlightthickness=0, borderwidth=0)
        self.canvas.grid(row=2, column=0)

        controls = ttk.Frame(body, style="Card.TFrame", padding=(14, 10, 14, 10))
        controls.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        self.vars = {}
        for key_ in ("X", "Y", "W", "H"):
            ttk.Label(controls, text=key_, style="Section.TLabel").pack(side="left")
            var = tk.StringVar()
            spin = ttk.Spinbox(controls, from_=0, to=99999, width=6, textvariable=var, command=self._fields_changed)
            spin.pack(side="left", padx=(6, 16))
            spin.bind("<Return>", lambda _e: self._fields_changed())
            spin.bind("<FocusOut>", lambda _e: self._fields_changed())
            self.vars[key_] = var
        self.keep_ratio = tk.BooleanVar(value=False)
        self.keep_ratio_check = ttk.Checkbutton(controls, variable=self.keep_ratio, command=self._keep_ratio_changed)
        self.keep_ratio_check.pack(side="left", padx=(4, 0))
        self.state_label = ttk.Label(controls, style="Muted.TLabel")
        self.state_label.pack(side="right")
        self.image_label = ttk.Label(controls, style="Muted.TLabel")
        self.image_label.pack(side="right", padx=(0, 16))

        ttk.Label(body, text=t("editor_help"), style="Muted.TLabel", wraplength=1000).grid(
            row=4, column=0, sticky="w", pady=(10, 0))

        buttons = ttk.Frame(body)
        buttons.grid(row=5, column=0, sticky="ew", pady=(12, 0))
        self.prev_btn = ttk.Button(buttons, text=t("editor_prev"), command=lambda: self.go(-1))
        self.prev_btn.pack(side="left")
        self.next_btn = ttk.Button(buttons, text=t("editor_next"), command=lambda: self.go(1))
        self.next_btn.pack(side="left", padx=(8, 0))
        self.remove_btn = ttk.Button(buttons, text=t("editor_remove"), command=self.remove, state="disabled")
        self.remove_btn.pack(side="left", padx=(24, 0))
        ttk.Button(buttons, text=t("editor_close"), command=self.close, width=10).pack(side="right")
        self.calc_btn = ttk.Button(buttons, text=t("editor_calc"), command=self.calculate, state="disabled")
        self.calc_btn.pack(side="right", padx=(0, 8))
        self.save_btn = ttk.Button(buttons, text=t("editor_save"), command=self.save, state="disabled",
                                   width=10)
        self.save_btn.pack(side="right", padx=(0, 8))
        self.restyle()

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_motion)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Motion>", self._on_hover)
        for k, (dx, dy) in {"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1)}.items():
            self.win.bind(f"<{k}>", lambda _e, dx=dx, dy=dy: self._nudge(dx, dy))
            self.win.bind(f"<Shift-{k}>", lambda _e, dx=dx, dy=dy: self._nudge(dx * 10, dy * 10))
        self.win.bind("<Escape>", lambda _e: self.close())
        self.win.bind("<Prior>", lambda _e: self._key(lambda: self.go(-1)))
        self.win.bind("<Next>", lambda _e: self._key(lambda: self.go(1)))
        self.win.bind("<Control-s>", lambda _e: self._key(self.save))
        self.win.bind("<Control-S>", lambda _e: self._key(self.save))

        # Results of the loading threads, run by the UI thread: Tk must only be used from the thread
        # that created it (calling it from a loading thread could hang the whole application)
        self._results: queue.Queue = queue.Queue()
        self.win.after(50, self._poll_results)
        self._show_table(key)
        self.win.after(1500, self._reveal)  # slow to read: shown anyway, with "Reading…"

    @staticmethod
    def _key(fn) -> str:
        fn()
        return "break"

    # Tables -----------------------------------------------------------------

    def go(self, delta: int) -> None:
        """Previous (-1) / next (+1) table, asking first about unsaved changes."""
        if self.table is None:
            return
        key = self.nav.step(self.table.key, delta)
        if key is None or not self._confirm_leave():
            return
        self._direction = delta
        self._show_table(key)

    def go_to(self, key: str) -> None:
        """Shows another table (View / edit position with the editor already open)."""
        if self._shown:
            self._take_focus()
        if self.table is not None and key == self.table.key:
            return
        if self._confirm_leave():
            self._show_table(key)

    def _confirm_leave(self) -> bool:
        """Unsaved changes: save them (yes), drop them (no) or stay (cancel)."""
        if not self._unsaved():
            return True
        answer = messagebox.askyesnocancel(t("editor_unsaved_title"), t("editor_unsaved_nav"), parent=self.win,
                                           icon="warning")
        if answer is None:
            return False
        if answer:
            self.save()
        return True

    def _show_table(self, key: str) -> None:
        table = self.nav.table(key)
        if table is None:
            return
        self.table = table
        self.saved, self.found = table.manual, table.found
        self.image, self.loaded = None, None
        self.detected, self.auto_source, self.calculating, self.pending_auto = None, "", False, False
        self.rect, self.modified, self.removed, self.saved_mismatch, self.drag = None, False, False, False, None
        self.canvas.delete("all")
        self._set_fields(None)
        self.win.title(t("editor_title", name=table.name))
        self.name_label.configure(text=table.name)
        self.image_label.configure(text="")
        self.keep_ratio_check.configure(text=t("editor_keep_ratio") + f" ({self.nav.aspect_ratio():g}:1)")
        self.message.configure(text=t("editor_loading"))
        self._refresh_nav()
        self._refresh_state()
        self.nav.shown(key)
        self._request(table.b2s_path)

    def _refresh_nav(self) -> None:
        tb = self.table
        if tb.index:
            self.counter_label.configure(text=t("editor_counter", i=tb.index, n=tb.count))
        else:
            self.counter_label.configure(text=t("editor_counter_out", n=tb.count))
        self.prev_btn.configure(state="normal" if self.nav.step(tb.key, -1) else "disabled")
        self.next_btn.configure(state="normal" if self.nav.step(tb.key, 1) else "disabled")
        if tb.checked:
            self.check_label.configure(text="✓  " + t("editor_checked"), style="Ok.TLabel")
        else:
            self.check_label.configure(text=t("editor_unchecked"), style="Muted.TLabel")

    def refresh_table(self) -> None:
        """The main list changed (filter, order, checks): updates the counter and buttons."""
        if self.table is None or not self.win.winfo_exists():
            return
        tb = self.nav.table(self.table.key)
        if tb is not None:
            self.table.index, self.table.count, self.table.checked = tb.index, tb.count, tb.checked
            self._refresh_nav()

    def clear_cache(self) -> None:
        """The files may have changed (changes applied): read them again."""
        self._cache.clear()

    # Loading ----------------------------------------------------------------

    def _later(self, fn) -> None:
        """From a loading thread: runs fn in the UI thread (never touches Tk itself)."""
        self._results.put(fn)

    def _poll_results(self) -> None:
        try:
            if not self.win.winfo_exists():
                return  # closed: the loading threads' results are dropped
        except tk.TclError:
            return
        try:
            while True:
                self._results.get_nowait()()
        except queue.Empty:
            pass
        self.win.after(50, self._poll_results)

    def _request(self, path: str) -> None:
        """Loads a table's score view in a thread (or takes it from the cache)."""
        if path in self._cache:
            if self.table is not None and self.table.b2s_path == path and self.loaded is None:
                self._loaded(self._cache[path])
            return
        if path in self._loading:
            return  # shown when it arrives
        self._loading.add(path)

        def work() -> None:
            res = _load_table(path)
            self._later(lambda: self._arrived(res))
        threading.Thread(target=work, daemon=True).start()

    def _arrived(self, res: _Loaded) -> None:
        self._loading.discard(res.path)
        if not res.error:
            self._cache[res.path] = res
            while len(self._cache) > self.CACHE_SIZE:
                self._cache.pop(next(iter(self._cache)))
        if self.table is not None and self.table.b2s_path == res.path and self.loaded is None:
            self._loaded(res)

    def _preload(self) -> None:
        """Reads the next table (in the last direction) while this one is reviewed."""
        if self.table is None:
            return
        key = self.nav.step(self.table.key, self._direction)
        tb = self.nav.table(key) if key else None
        if tb is not None:
            self._request(tb.b2s_path)

    def _loaded(self, res: _Loaded) -> None:
        if not self.win.winfo_exists():
            return
        self.loaded = res
        if res.error:
            self.message.configure(text=res.error)
        else:
            self._show_image(res.image)
            found = self.found
            if found is not None and (found.image_w, found.image_h) == res.image.size:
                self._auto_known(found.rect, "found")
            elif res.existing is not None:
                self._auto_known(res.existing, "file")
            elif self.rect is None and not self.saved_mismatch:
                self.message.configure(text=t("editor_not_calculated"))
            self._draw()
            self._refresh_state()
        self._reveal()
        self._preload()

    def _reveal(self) -> None:
        """Shows the window, centered over the main window, the first time."""
        if self._shown or not self.win.winfo_exists():
            return
        self._place_window()  # centered: not shown yet
        self._shown = True
        self.win.deiconify()
        self._take_focus()

    def _show_image(self, image: Image.Image) -> None:
        self.image = image
        screen_w, screen_h = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        self.scale = min(1.0, screen_w * 0.75 / image.width, screen_h * 0.56 / image.height)
        iw, ih = max(1, round(image.width * self.scale)), max(1, round(image.height * self.scale))
        shown = image.convert("RGB").resize((iw, ih), Image.LANCZOS) if self.scale < 1 else image.convert("RGB")
        self.photo = ImageTk.PhotoImage(shown)
        # The canvas only grows (the window doesn't jump between tables); the image is centered in it
        cw = max(iw, int(self.canvas.cget("width"))) if self._placed else iw
        ch = max(ih, int(self.canvas.cget("height"))) if self._placed else ih
        self.offset = ((cw - iw) // 2, (ch - ih) // 2)
        self.canvas.configure(width=cw, height=ch)
        self.canvas.delete("all")
        self.canvas.create_image(*self.offset, image=self.photo, anchor="nw")
        self.image_label.configure(text=t("editor_image", w=image.width, h=image.height))
        self._place_window()
        self.message.configure(text="")
        if self.saved is not None:
            if (self.saved.image_w, self.saved.image_h) == (image.width, image.height):
                self._set_rect(self.saved.rect, modified=False)
            else:
                self.message.configure(text=t("editor_mismatch", mw=self.saved.image_w, mh=self.saved.image_h,
                                              w=image.width, h=image.height))
                self.saved_mismatch = True
        self._refresh_state()

    def _auto_known(self, rect: Rect, source: str) -> None:
        """The table's automatic position (found, or in the file): shown unless it has a manual one."""
        self.detected = rect
        self.auto_source = source
        if self.rect is None and not self.removed and not self.saved_mismatch:
            self._set_rect(rect, modified=False)

    def _fallback(self) -> Rect:
        return Rect(self.image.width // 8, self.image.height // 3, self.image.width * 3 // 4, self.image.height // 4)

    # Drawing ----------------------------------------------------------------

    def _to_canvas(self, r: Rect) -> tuple[float, float, float, float]:
        s, (ox, oy) = self.scale, self.offset
        return ox + r.x * s, oy + r.y * s, ox + (r.x + r.w) * s, oy + (r.y + r.h) * s

    def _handles(self) -> dict[str, tuple[float, float]]:
        x0, y0, x1, y1 = self._to_canvas(self.rect)
        xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
        return {"nw": (x0, y0), "n": (xm, y0), "ne": (x1, y0), "e": (x1, ym),
                "se": (x1, y1), "s": (xm, y1), "sw": (x0, y1), "w": (x0, ym)}

    def _draw(self) -> None:
        self.canvas.delete("overlay")
        if self.removed or self.image is None:
            return
        if self.detected is not None and self.detected != self.rect:
            self.canvas.create_rectangle(*self._to_canvas(self.detected), outline=BLUE, width=2, dash=(6, 4),
                                         tags="overlay")
        if self.rect is None:
            return
        self.canvas.create_rectangle(*self._to_canvas(self.rect), outline=RED, width=2, tags="overlay")
        for hx, hy in self._handles().values():
            self.canvas.create_rectangle(hx - HANDLE, hy - HANDLE, hx + HANDLE, hy + HANDLE,
                                         fill=RED, outline="white", tags="overlay")

    def _set_fields(self, rect: Rect | None) -> None:
        self._updating_fields = True
        values = ("", "", "", "") if rect is None else (rect.x, rect.y, rect.w, rect.h)
        for k, value in zip("XYWH", values):
            self.vars[k].set(str(value))
        self._updating_fields = False

    def _set_rect(self, rect: Rect, modified: bool = True) -> None:
        self.rect = clamp_rect(rect, self.image.width, self.image.height)
        if modified:
            self.modified = True
        self._set_fields(self.rect)
        self._draw()
        self._refresh_state()

    def _place_window(self) -> None:
        """Centers the window over the main window the first time; afterwards it stays
        where it is, only kept inside the screen if it grew."""
        try:
            self.win.update_idletasks()
            top = self.parent.winfo_toplevel()
            w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
            if self._placed and self._shown:
                x, y = self.win.winfo_x(), self.win.winfo_y()
            else:
                x = top.winfo_rootx() + (top.winfo_width() - w) // 2
                y = top.winfo_rooty() + (top.winfo_height() - h) // 2
            area = _work_area(top)  # keep it on the monitor of the main window
            if area is not None:
                left, upper, right, lower = area
                x = max(left, min(x, right - w))
                y = max(upper, min(y, lower - h - 40))  # 40: title bar
            self.win.geometry(f"+{x}+{y}")
            self._placed = True
        except tk.TclError:
            pass

    def _take_focus(self) -> None:
        """Brings the window to the front with the keyboard focus (Esc, arrow keys), also once
        it is shown: Windows may not give the focus to a new window by itself."""
        def take() -> None:
            try:
                if self.win.winfo_exists():
                    self.win.deiconify()
                    self.win.lift()
                    self.win.focus_force()
            except tk.TclError:
                pass
        take()
        self.win.after(150, take)

    def restyle(self) -> None:
        """Colors that depend on the light / dark theme."""
        if not self.win.winfo_exists():
            return
        p = theme.current()
        self.win.configure(background=p.bg)
        self.canvas.configure(background=p.canvas_bg)
        theme.style_title_bar(self.win, p.mode)

    def _refresh_state(self) -> None:
        if self.removed:
            key = "editor_state_removed" if self.modified else "editor_state_removed_saved"
            self.state_label.configure(text="●  " + t(key), style="Warn.TLabel")
        elif self.calculating:
            self.state_label.configure(text="●  " + t("editor_state_calculating"), style="Muted.TLabel")
        elif self.rect is None:
            text = "" if self.image is None else "●  " + t("editor_state_none")
            self.state_label.configure(text=text, style="Muted.TLabel")
        elif self.modified:
            self.state_label.configure(text="●  " + t("editor_state_modified"), style="Warn.TLabel")
        elif self.saved is not None:
            self.state_label.configure(text="●  " + t("editor_state_manual"), style="Ok.TLabel")
        elif self.pending_auto:
            self.state_label.configure(text="●  " + t("editor_state_calculated"), style="Warn.TLabel")
        else:
            self.state_label.configure(text="●  " + t(f"editor_state_{self.auto_source}"), style="Muted.TLabel")
        can_save = (self.rect is not None and self.image is not None) or (self.removed and self.modified)
        self.save_btn.configure(state="normal" if can_save and not self.calculating else "disabled")
        self.calc_btn.configure(state="normal" if self.image is not None and not self.calculating else "disabled")
        self.remove_btn.configure(state="normal" if self.rect is not None and not self.calculating else "disabled")

    # Mouse / keyboard -------------------------------------------------------

    def _hit(self, x: float, y: float) -> str | None:
        if self.rect is None:
            return None
        for mode, (hx, hy) in self._handles().items():
            if abs(x - hx) <= GRAB and abs(y - hy) <= GRAB:
                return mode
        x0, y0, x1, y1 = self._to_canvas(self.rect)
        near_x = x0 - GRAB / 2 <= x <= x1 + GRAB / 2
        near_y = y0 - GRAB / 2 <= y <= y1 + GRAB / 2
        if near_x and abs(y - y0) <= GRAB / 2:
            return "n"
        if near_x and abs(y - y1) <= GRAB / 2:
            return "s"
        if near_y and abs(x - x0) <= GRAB / 2:
            return "w"
        if near_y and abs(x - x1) <= GRAB / 2:
            return "e"
        if x0 < x < x1 and y0 < y < y1:
            return "move"
        return None

    def _on_hover(self, event) -> None:
        if self.drag is None:
            self.canvas.configure(cursor=CURSORS.get(self._hit(event.x, event.y), ""))

    def _on_press(self, event) -> None:
        self.canvas.focus_set()
        mode = self._hit(event.x, event.y)
        self.drag = (mode, event.x, event.y, self.rect) if mode else None

    def _on_motion(self, event) -> None:
        if self.drag is None or self.image is None:
            return
        mode, sx, sy, start = self.drag
        dx = round((event.x - sx) / self.scale)
        dy = round((event.y - sy) / self.scale)
        ratio = self.nav.aspect_ratio() if self.keep_ratio.get() and mode != "move" else None
        new = drag_rect(start, mode, dx, dy, self.image.width, self.image.height, ratio)
        if new != self.rect:
            self._set_rect(new)

    def _on_release(self, _event) -> None:
        self.drag = None

    def _nudge(self, dx: int, dy: int) -> str | None:
        if self.rect is None or isinstance(self.win.focus_get(), (ttk.Spinbox, tk.Spinbox)):
            return None
        self._set_rect(drag_rect(self.rect, "move", dx, dy, self.image.width, self.image.height))
        return "break"

    def _fields_changed(self) -> None:
        if self._updating_fields or self.rect is None:
            return
        try:
            values = [int(float(self.vars[k].get())) for k in "XYWH"]
        except ValueError:
            self._set_rect(self.rect, modified=self.modified)  # restore the fields
            return
        iw, ih = self.image.width, self.image.height
        ratio = self.nav.aspect_ratio()
        new = clamp_rect(Rect(*values), iw, ih)
        if self.keep_ratio.get() and (new.w, new.h) != (self.rect.w, self.rect.h):
            # The side typed sets the other one
            if new.w != self.rect.w:
                new = resize_keep_ratio(new, new.w, None, ratio, iw, ih)
            else:
                new = resize_keep_ratio(new, None, new.h, ratio, iw, ih)
        if new != self.rect:
            self._set_rect(new)
        else:
            self._set_rect(self.rect, modified=self.modified)

    def _keep_ratio_changed(self) -> None:
        """Checking 'keep the ratio' fits the current rectangle to it at once."""
        if not self.keep_ratio.get() or self.rect is None or self.image is None:
            return
        new = fit_ratio(self.rect, self.nav.aspect_ratio(), self.image.width, self.image.height)
        if new != self.rect:
            self._set_rect(new)

    # Actions ----------------------------------------------------------------

    def remove(self) -> None:
        """Takes the DMD out: on Save, the table forgets its positions and is unchecked."""
        if self.rect is None:
            return
        self.removed = True
        self.modified = True
        self.rect = None
        self.drag = None
        self._set_fields(None)
        self.message.configure(text=t("editor_removed"))
        self._draw()
        self._refresh_state()

    def save(self) -> None:
        """Saves and checks the table (or unchecks it if the DMD was removed); the window stays open.
        A position moved by hand is saved as manual; the automatic one, untouched, stays automatic."""
        tb = self.table
        if tb is None:
            return
        if self.removed:
            if not self.modified:
                return
            self.nav.remove(tb.key)
            self.saved = self.found = None
            self.pending_auto = False
            tb.checked = False
            self.modified = False
            self.message.configure(text=t("editor_removed_saved"))
        else:
            if self.rect is None or self.image is None:
                return
            position = ManualPosition(self.rect, self.image.width, self.image.height)
            if self.modified or self.saved is not None:
                self.nav.save_manual(tb.key, position)
                self.saved = position
                self.saved_mismatch = False
                self.message.configure(text=t("editor_saved_manual"))
            else:
                self.nav.save_auto(tb.key, position)
                self.found = position
                self.detected, self.auto_source = position.rect, "found"  # accepted: kept as found
                self.message.configure(text=t("editor_saved_auto"))
            tb.checked = True
            self.modified = False
            self.pending_auto = False
        self._refresh_nav()
        self._draw()
        self._refresh_state()

    def calculate(self) -> None:
        """Calculates the automatic position (the detection); Save accepts it."""
        if self.image is None or self.calculating:
            return
        if self.saved is not None:
            if not messagebox.askyesno(t("editor_calc"), t("editor_calc_confirm"), parent=self.win):
                return
            self.nav.reset_manual(self.table.key)
            self.saved = None
            self.saved_mismatch = False
        self.modified = False
        self.removed = False
        self.calculating = True
        self.message.configure(text=t("editor_calculating"))
        self._draw()
        self._refresh_state()
        table, image, aspect = self.table, self.image, self.nav.aspect_ratio()

        def work() -> None:
            rect, narrow = _calculate(image, aspect)
            self._later(lambda: self._calculated(table, rect, narrow))
        threading.Thread(target=work, daemon=True).start()

    def _calculated(self, table: EditorTable, rect: Rect | None, narrow: Rect | None) -> None:
        if self.table is not table or not self.win.winfo_exists():
            return  # another table is shown now
        self.calculating = False
        if rect is not None:
            self.detected, self.auto_source = rect, "calculated"
            self.pending_auto = True
            self.message.configure(text=t("editor_calculated"))
            self._set_rect(rect, modified=False)
        else:
            if narrow is not None:
                self.message.configure(text=t("editor_too_narrow", w=narrow.w, iw=self.image.width))
            else:
                self.message.configure(text=t("editor_no_detection"))
            self._set_rect(self.rect or self._fallback(), modified=True)
        self._draw()
        self._refresh_state()

    def _unsaved(self) -> bool:
        return (self.modified and (self.rect is not None or self.removed)) or (self.pending_auto and not self.removed)

    def close(self) -> None:
        if not self.win.winfo_exists():
            return
        if self._unsaved():
            if not messagebox.askyesno(t("editor_unsaved_title"), t("editor_unsaved"), parent=self.win,
                                       icon="warning", default="no"):
                return
        self.destroy()

    def destroy(self) -> None:
        """Closes without asking."""
        if self.win.winfo_exists():
            self.win.destroy()
        self.nav.closed()
