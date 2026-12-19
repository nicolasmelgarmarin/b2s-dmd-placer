# SPDX-License-Identifier: GPL-3.0-or-later
"""Position editor: shows the score view image of a backglass with its DMD
area, which can be moved and resized with the mouse, then saved as a manual
position (used instead of the automatic detection) or reset to the automatic
detection."""

from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from typing import Callable

from PIL import Image, ImageTk

from .b2s_file import B2SError, ManualPosition, detect_on_image, load_dmd_image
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


class PositionEditor:
    def __init__(self, parent: tk.Misc, name: str, b2s_path: str, aspect_ratio: float,
                 manual: ManualPosition | None,
                 on_save: Callable[[ManualPosition], None],
                 on_reset: Callable[[], None],
                 on_close: Callable[[], None] | None = None):
        self.parent = parent
        self.b2s_path = b2s_path
        self.aspect_ratio = aspect_ratio
        self.saved = manual           # the saved manual position, if any
        self.on_save = on_save
        self.on_reset = on_reset
        self.on_close = on_close
        self.image: Image.Image | None = None
        self.detected: Rect | None = None
        self.detection_done = False
        self.rect: Rect | None = None   # current rectangle (image pixels)
        self.modified = False
        self.saved_mismatch = False   # the saved position doesn't fit the image
        self.scale = 1.0
        self.drag: tuple[str, int, int, Rect] | None = None
        self._updating_fields = False

        self.win = tk.Toplevel(parent)
        self.win.title(t("editor_title", name=name))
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
        ttk.Label(header, text=name, style="Muted.TLabel").grid(row=1, column=0, sticky="w")
        self.image_label = ttk.Label(header, style="Muted.TLabel")
        self.image_label.grid(row=0, column=1, rowspan=2, sticky="e")

        self.message = ttk.Label(body, text=t("editor_loading"), style="Info.TLabel", wraplength=1000)
        self.message.grid(row=1, column=0, sticky="w", pady=(10, 8))
        self.canvas = tk.Canvas(body, width=640, height=200, highlightthickness=0, borderwidth=0)
        self.canvas.grid(row=2, column=0)

        controls = ttk.Frame(body, style="Card.TFrame", padding=(14, 10, 14, 10))
        controls.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        self.vars = {}
        for key in ("X", "Y", "W", "H"):
            ttk.Label(controls, text=key, style="Section.TLabel").pack(side="left")
            var = tk.StringVar()
            spin = ttk.Spinbox(controls, from_=0, to=99999, width=6, textvariable=var, command=self._fields_changed)
            spin.pack(side="left", padx=(6, 16))
            spin.bind("<Return>", lambda _e: self._fields_changed())
            spin.bind("<FocusOut>", lambda _e: self._fields_changed())
            self.vars[key] = var
        self.keep_ratio = tk.BooleanVar(value=False)
        ttk.Checkbutton(controls, text=t("editor_keep_ratio") + f" ({aspect_ratio:g}:1)",
                        variable=self.keep_ratio, command=self._keep_ratio_changed).pack(side="left", padx=(4, 0))
        self.state_label = ttk.Label(controls, style="Muted.TLabel")
        self.state_label.pack(side="right")

        ttk.Label(body, text=t("editor_help"), style="Muted.TLabel", wraplength=1000).grid(
            row=4, column=0, sticky="w", pady=(10, 0))

        buttons = ttk.Frame(body)
        buttons.grid(row=5, column=0, sticky="ew", pady=(12, 0))
        ttk.Button(buttons, text=t("editor_close"), command=self.close, width=10).pack(side="right")
        self.reset_btn = ttk.Button(buttons, text=t("editor_reset"), command=self.reset, state="disabled")
        self.reset_btn.pack(side="right", padx=(0, 8))
        self.save_btn = ttk.Button(buttons, text=t("editor_save"), command=self.save, state="disabled",
                                   width=10)
        self.save_btn.pack(side="right", padx=(0, 8))
        self.restyle()
        self._center_on_parent()
        self._take_focus()

        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_motion)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.canvas.bind("<Motion>", self._on_hover)
        for key, (dx, dy) in {"Left": (-1, 0), "Right": (1, 0), "Up": (0, -1), "Down": (0, 1)}.items():
            self.win.bind(f"<{key}>", lambda _e, dx=dx, dy=dy: self._nudge(dx, dy))
            self.win.bind(f"<Shift-{key}>", lambda _e, dx=dx, dy=dy: self._nudge(dx * 10, dy * 10))
        self.win.bind("<Escape>", lambda _e: self.close())

        # Results of the loading thread, run by the UI thread: Tk must only be used from the thread
        # that created it (calling it from the loading thread could hang the whole application)
        self._results: queue.Queue = queue.Queue()
        self.win.after(50, self._poll_results)
        threading.Thread(target=self._load, daemon=True).start()

    # Loading ----------------------------------------------------------------

    def _later(self, fn) -> None:
        """From the loading thread: runs fn in the UI thread (never touches Tk itself)."""
        self._results.put(fn)

    def _poll_results(self) -> None:
        try:
            if not self.win.winfo_exists():
                return  # closed: the loading thread's results are dropped
        except tk.TclError:
            return
        try:
            while True:
                self._results.get_nowait()()
        except queue.Empty:
            pass
        self.win.after(50, self._poll_results)

    def _load(self) -> None:
        try:
            image = load_dmd_image(self.b2s_path)
        except B2SError as e:
            msg = error_text(e.code, e.detail)
            self._later(lambda: self._show_error(msg))
            return
        except Exception as e:  # noqa: BLE001 - shown to the user
            msg = f"{type(e).__name__}: {e}"
            self._later(lambda: self._show_error(msg))
            return
        self._later(lambda: self._show_image(image))
        try:
            detected = detect_on_image(image, self.aspect_ratio)
        except B2SError:
            detected = None
        except Exception:  # noqa: BLE001 - detection is only a suggestion here
            detected = None
        self._later(lambda: self._detection_finished(detected))

    def _show_error(self, msg: str) -> None:
        if self.win.winfo_exists():
            self.message.configure(text=msg)

    def _show_image(self, image: Image.Image) -> None:
        if not self.win.winfo_exists():
            return
        self.image = image
        screen_w, screen_h = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        self.scale = min(1.0, screen_w * 0.75 / image.width, screen_h * 0.56 / image.height)
        cw, ch = max(1, round(image.width * self.scale)), max(1, round(image.height * self.scale))
        shown = image.convert("RGB").resize((cw, ch), Image.LANCZOS) if self.scale < 1 else image.convert("RGB")
        self.photo = ImageTk.PhotoImage(shown)
        self.canvas.configure(width=cw, height=ch)
        self.canvas.create_image(0, 0, image=self.photo, anchor="nw")
        self.image_label.configure(text=t("editor_image", w=image.width, h=image.height))
        self._center_on_parent()  # its size changed with the image
        if self.saved is not None:
            if (self.saved.image_w, self.saved.image_h) == (image.width, image.height):
                self._set_rect(self.saved.rect, modified=False)
                self.message.configure(text=t("editor_detecting"))
            else:
                self.message.configure(text=t("editor_mismatch", mw=self.saved.image_w, mh=self.saved.image_h,
                                              w=image.width, h=image.height))
                self.saved_mismatch = True
        else:
            self.message.configure(text=t("editor_detecting"))
        self.reset_btn.configure(state="normal" if self.saved is not None else "disabled")
        self._refresh_state()

    def _detection_finished(self, detected: Rect | None) -> None:
        if not self.win.winfo_exists():
            return
        self.detected = detected
        self.detection_done = True
        if detected is None:
            self.message.configure(text=t("editor_no_detection"))
        elif not self.saved_mismatch:
            self.message.configure(text="")
        if self.rect is None:
            fallback = Rect(self.image.width // 8, self.image.height // 3, self.image.width * 3 // 4, self.image.height // 4)
            self._set_rect(detected or fallback, modified=detected is None)
        self._draw()

    # Drawing ----------------------------------------------------------------

    def _to_canvas(self, r: Rect) -> tuple[float, float, float, float]:
        s = self.scale
        return r.x * s, r.y * s, (r.x + r.w) * s, (r.y + r.h) * s

    def _handles(self) -> dict[str, tuple[float, float]]:
        x0, y0, x1, y1 = self._to_canvas(self.rect)
        xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
        return {"nw": (x0, y0), "n": (xm, y0), "ne": (x1, y0), "e": (x1, ym),
                "se": (x1, y1), "s": (xm, y1), "sw": (x0, y1), "w": (x0, ym)}

    def _draw(self) -> None:
        self.canvas.delete("overlay")
        if self.detected is not None and self.detected != self.rect:
            self.canvas.create_rectangle(*self._to_canvas(self.detected), outline=BLUE, width=2, dash=(6, 4), tags="overlay")
        if self.rect is None:
            return
        self.canvas.create_rectangle(*self._to_canvas(self.rect), outline=RED, width=2, tags="overlay")
        for hx, hy in self._handles().values():
            self.canvas.create_rectangle(hx - HANDLE, hy - HANDLE, hx + HANDLE, hy + HANDLE,
                                         fill=RED, outline="white", tags="overlay")

    def _set_rect(self, rect: Rect, modified: bool = True) -> None:
        self.rect = clamp_rect(rect, self.image.width, self.image.height)
        if modified:
            self.modified = True
        self._updating_fields = True
        for key, value in zip("XYWH", (self.rect.x, self.rect.y, self.rect.w, self.rect.h)):
            self.vars[key].set(str(value))
        self._updating_fields = False
        self._draw()
        self._refresh_state()

    def _center_on_parent(self) -> None:
        """Places the window over the center of the main window, inside the screen."""
        try:
            self.win.update_idletasks()
            top = self.parent.winfo_toplevel()
            w, h = self.win.winfo_reqwidth(), self.win.winfo_reqheight()
            x = top.winfo_rootx() + (top.winfo_width() - w) // 2
            y = top.winfo_rooty() + (top.winfo_height() - h) // 2
            area = _work_area(top)  # keep it on the monitor of the main window
            if area is not None:
                left, upper, right, lower = area
                x = max(left, min(x, right - w))
                y = max(upper, min(y, lower - h - 40))  # 40: title bar
            self.win.geometry(f"+{x}+{y}")
        except tk.TclError:
            pass

    def _take_focus(self) -> None:
        """Brings the window to the front with the keyboard focus (Esc, arrow keys), also once
        it is shown: Windows may not give the focus to a new window by itself."""
        def take() -> None:
            try:
                if self.win.winfo_exists():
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
        if self.rect is None:
            self.state_label.configure(text="", style="Muted.TLabel")
        elif self.modified:
            self.state_label.configure(text="●  " + t("editor_state_modified"), style="Warn.TLabel")
        elif self.saved is not None:
            self.state_label.configure(text="●  " + t("editor_state_manual"), style="Ok.TLabel")
        else:
            self.state_label.configure(text="●  " + t("editor_state_auto"), style="Muted.TLabel")
        self.save_btn.configure(state="normal" if self.rect is not None else "disabled")
        self.reset_btn.configure(state="normal" if (self.saved is not None or self.modified) else "disabled")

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
        ratio = self.aspect_ratio if self.keep_ratio.get() and mode != "move" else None
        self._set_rect(drag_rect(start, mode, dx, dy, self.image.width, self.image.height, ratio))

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
        new = clamp_rect(Rect(*values), iw, ih)
        if self.keep_ratio.get() and (new.w, new.h) != (self.rect.w, self.rect.h):
            # The side typed sets the other one
            if new.w != self.rect.w:
                new = resize_keep_ratio(new, new.w, None, self.aspect_ratio, iw, ih)
            else:
                new = resize_keep_ratio(new, None, new.h, self.aspect_ratio, iw, ih)
        if new != self.rect:
            self._set_rect(new)
        else:
            self._set_rect(self.rect, modified=self.modified)

    def _keep_ratio_changed(self) -> None:
        """Checking 'keep the ratio' fits the current rectangle to it at once."""
        if not self.keep_ratio.get() or self.rect is None or self.image is None:
            return
        new = fit_ratio(self.rect, self.aspect_ratio, self.image.width, self.image.height)
        if new != self.rect:
            self._set_rect(new)

    # Actions ----------------------------------------------------------------

    def save(self) -> None:
        if self.rect is None or self.image is None:
            return
        manual = ManualPosition(self.rect, self.image.width, self.image.height)
        self.on_save(manual)
        self.saved = manual
        self.saved_mismatch = False
        self.modified = False
        self.close()  # saved: nothing left to do here

    def reset(self) -> None:
        if self.saved is not None:
            if not messagebox.askyesno(t("editor_reset"), t("editor_reset_confirm"), parent=self.win):
                return
            self.on_reset()
            self.saved = None
            self.saved_mismatch = False
        self.modified = False
        if not self.detection_done:
            self.rect = None
            self.canvas.delete("overlay")
            self.message.configure(text=t("editor_detecting"))
            self._refresh_state()
            return
        if self.detected is not None:
            self.message.configure(text="")
            self._set_rect(self.detected, modified=False)
        else:
            self.message.configure(text=t("editor_no_detection"))
            self._refresh_state()

    def close(self) -> None:
        if not self.win.winfo_exists():
            return
        if self.modified and self.rect is not None:
            if not messagebox.askyesno(t("editor_unsaved_title"), t("editor_unsaved"), parent=self.win,
                                       icon="warning", default="no"):
                return
        self.win.destroy()
        if self.on_close is not None:
            self.on_close()
