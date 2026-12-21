# SPDX-License-Identifier: GPL-3.0-or-later
"""Graphical user interface (tkinter)."""

from __future__ import annotations

import concurrent.futures
import datetime
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .b2s_file import ApplyResult, FindResult, ManualPosition, find_position, process_b2s
from .config import Settings
from .editor import EditorTable, PositionEditor
from .scanner import DmdDeviceIni, Kind, TableEntry, find_tables, scan_tables
from . import theme
from .session import Found, Session
from .strings import error_text, t

CHECKED_MARK = "☑"
UNCHECKED_MARK = "☐"
DISABLED_MARK = "—"

ASPECTS = [(4.0, "aspect_4"), (3.0, "aspect_3"), (8.0, "aspect_8")]

COLUMNS = ("check", "table", "path", "rom", "status")


# Modifier bits of a key event that are not plain typing (Control, and Alt: 0x20000 on Windows,
# Mod1 elsewhere; on Windows Mod1 is Num Lock)
_CTRL_ALT = 0x0004 | (0x20000 if sys.platform == "win32" else 0x0008)


def _short(text: str, limit: int = 42) -> str:
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _wheel_lines() -> int:
    """Rows to scroll per mouse wheel notch: the Windows setting (3 by default)."""
    global _WHEEL_LINES
    if _WHEEL_LINES is None:
        _WHEEL_LINES = 3
        if sys.platform == "win32":
            try:
                import ctypes
                value = ctypes.c_uint(0)
                # SPI_GETWHEELSCROLLLINES; 0xFFFFFFFF means "one page": use 10 rows
                if ctypes.windll.user32.SystemParametersInfoW(0x0068, 0, ctypes.byref(value), 0):
                    _WHEEL_LINES = 10 if value.value == 0xFFFFFFFF else max(1, min(int(value.value), 20))
            except Exception:
                pass
    return _WHEEL_LINES


_WHEEL_LINES: int | None = None


def _max_workers() -> int:
    return max(1, min((os.cpu_count() or 2) - 1, 6))


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.settings = Settings.load()

        self.entries: dict[str, TableEntry] = {}  # tree item id -> entry
        self.checked: dict[str, bool] = {}
        self.status_override: dict[str, str] = {}
        self.found: dict[str, Found] = {}  # positions found by "Find DMD positions"
        self.narrow: set[str] = set()      # tables whose found area was too small (unchecked, red)
        self._find_narrow = 0              # of them, in the running search
        self._job_manual: dict[str, bool] = {}
        self._find_aspect = 4.0  # aspect ratio of the running search  # tables being applied: with a manual position?
        self.scanned_dir = ""
        self.scanned_with_ini = False
        self.events: queue.Queue = queue.Queue()
        self.stop_event = threading.Event()
        self.worker: threading.Thread | None = None
        # True from the start of a background operation until the UI has
        # processed its end (the thread itself ends slightly earlier)
        self.running = False
        self.sort_state: tuple[str, bool] = ("table", False)
        self.editors: set[PositionEditor] = set()
        self._wheel_rest = 0.0     # fraction of a row left from the last wheel events
        self._scroll_pending = 0   # rows still to scroll (animated)
        self._scroll_job = None
        self._typeahead = ""       # letters typed on the list (jump to a table by its name)
        self._typeahead_time = 0.0
        self.scanned_at = ""
        self._session_ready = False  # no session written before the last one is loaded
        self._session_job = None

        self._build()
        self._refresh_summary()
        self._update_view_button()
        self._load_session()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(100, self._poll_events)
        # The title bar color only takes once the window is on screen
        self.root.after(150, lambda: theme.style_title_bar(self.root, theme.current().mode))

    ###########################################################################
    # Layout

    def _build(self) -> None:
        root = self.root
        root.title(f"{t('app_title')}  v{__version__}")
        root.geometry("1320x820")
        root.minsize(1180, 620)
        root.columnconfigure(0, weight=1)
        root.rowconfigure(0, weight=1)
        self.palette = theme.apply(root, self.settings.theme)

        body = ttk.Frame(root, padding=(20, 14, 20, 12))
        body.grid(row=0, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(4, weight=1)

        # Header ----------------------------------------------------------------
        header = ttk.Frame(body)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        header.columnconfigure(0, weight=1)
        ttk.Label(header, text=t("app_name"), style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(header, text=t("app_tagline", version=__version__), style="Muted.TLabel").grid(
            row=1, column=0, sticky="w")
        self.theme_var = tk.StringVar(value=self.settings.theme)
        self.theme_btn = ttk.Menubutton(header, text=t(f"theme_{self.settings.theme}"))
        theme_menu = tk.Menu(self.theme_btn, tearoff=False)
        for name in theme.THEMES:
            theme_menu.add_radiobutton(label=t(f"theme_{name}"), value=name, variable=self.theme_var,
                                       command=self._change_theme)
        self.theme_btn.configure(menu=theme_menu)
        self.theme_btn.grid(row=0, column=1, rowspan=2, sticky="e")
        self.rainbow = tk.Canvas(header, height=3, highlightthickness=0, borderwidth=0)
        self.rainbow.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        self.rainbow.bind("<Configure>", self._draw_rainbow)

        # Settings card -----------------------------------------------------------
        cfg = ttk.Frame(body, style="Card.TFrame", padding=(16, 12, 16, 14))
        cfg.grid(row=1, column=0, sticky="ew")
        cfg.columnconfigure(1, weight=1)
        ttk.Label(cfg, text=t("settings"), style="Section.TLabel").grid(row=0, column=0, columnspan=4,
                                                                         sticky="w", pady=(0, 8))

        self.ini_var = tk.StringVar(value=self.settings.ini_path)
        self.dir_var = tk.StringVar(value=self.settings.tables_dir)
        # Tables folder first (required), then DmdDevice.ini (optional); created
        # in this order so that Tab moves through them top to bottom
        self._field_label(cfg, 1, t("tables_dir"), t("tables_dir_hint"))
        self.dir_entry = ttk.Entry(cfg, textvariable=self.dir_var)
        self.dir_entry.grid(row=1, column=1, sticky="ew", pady=4)
        self.dir_btn = ttk.Button(cfg, text=t("browse"), command=self._browse_dir)
        self.dir_btn.grid(row=1, column=2, padx=(8, 0), pady=4, sticky="ew")
        self._field_label(cfg, 2, t("ini_path"), t("ini_path_hint"))
        self.ini_entry = ttk.Entry(cfg, textvariable=self.ini_var)
        self.ini_entry.grid(row=2, column=1, sticky="ew", pady=4)
        self.ini_btn = ttk.Button(cfg, text=t("browse"), command=self._browse_ini)
        self.ini_btn.grid(row=2, column=2, padx=(8, 0), pady=4, sticky="ew")
        self.ini_clear_btn = ttk.Button(cfg, text=t("clear"), command=lambda: self.ini_var.set(""))
        self.ini_clear_btn.grid(row=2, column=3, padx=(8, 0), pady=4, sticky="ew")

        self._field_label(cfg, 3, t("aspect"), None)
        opts = ttk.Frame(cfg)
        opts.grid(row=3, column=1, columnspan=3, sticky="w", pady=(4, 0))
        current = next((i for i, (v, _) in enumerate(ASPECTS) if v == self.settings.aspect_ratio), 0)
        self.aspect_combo = ttk.Combobox(opts, state="readonly", width=28, values=[t(key) for _, key in ASPECTS])
        self.aspect_combo.current(current)
        self.aspect_combo.pack(side="left")
        self.aspect_combo.bind("<<ComboboxSelected>>", lambda _e: self._aspect_changed())
        self.backup_var = tk.BooleanVar(value=self.settings.backup)
        self.backup_check = ttk.Checkbutton(opts, text=t("backup"), variable=self.backup_var)
        self.backup_check.pack(side="left", padx=(24, 0))

        # Actions and counters ----------------------------------------------------
        actions = ttk.Frame(body)
        actions.grid(row=2, column=0, sticky="ew", pady=(14, 10))
        self.scan_btn = ttk.Button(actions, text=t("scan"), command=self._scan, width=14)
        self.scan_btn.pack(side="left")
        self.find_btn = ttk.Button(actions, text=t("find"), command=self._find, width=18)
        self.find_btn.pack(side="left", padx=(8, 0))
        self.apply_btn = ttk.Button(actions, text=t("apply"), command=self._apply, width=16)
        self.apply_btn.pack(side="left", padx=(8, 0))
        self.cancel_btn = ttk.Button(actions, text=t("cancel"), command=self._cancel, state="disabled")
        self.cancel_btn.pack(side="left", padx=(8, 0))
        ttk.Separator(actions, orient="vertical").pack(side="left", fill="y", padx=14, pady=4)
        self.view_btn = ttk.Button(actions, text=t("view_position"), command=self._view_selected)
        self.view_btn.pack(side="left")
        ttk.Separator(actions, orient="vertical").pack(side="left", fill="y", padx=14, pady=4)
        self.all_btn = ttk.Button(actions, text=t("select_all"), command=lambda: self._check_many("all"))
        self.all_btn.pack(side="left")
        self.none_btn = ttk.Button(actions, text=t("select_none"), command=lambda: self._check_many("none"))
        self.none_btn.pack(side="left", padx=(8, 0))
        self.cand_btn = ttk.Button(actions, text=t("select_candidates"), command=lambda: self._check_many("candidates"))
        self.cand_btn.pack(side="left", padx=(8, 0))

        # Filter -------------------------------------------------------------------
        filt = ttk.Frame(body)
        filt.grid(row=3, column=0, sticky="ew", pady=(0, 8))
        ttk.Label(filt, text=t("filter"), style="Body.TLabel").pack(side="left", padx=(0, 8))
        self.filter_var = tk.StringVar()
        self.filter_entry = ttk.Entry(filt, textvariable=self.filter_var, width=40)
        self.filter_entry.pack(side="left")
        self.filter_clear_btn = ttk.Button(filt, text=t("clear"), command=self._clear_filter)
        self.filter_clear_btn.pack(side="left", padx=(8, 0))
        self.filter_info = ttk.Label(filt, text="", style="Muted.TLabel")
        self.filter_info.pack(side="left", padx=(14, 0))
        # Counters, on the right of the filter row
        stats = ttk.Frame(filt)
        stats.pack(side="right")
        self.stat_labels = {}
        for key, style in (("manual", "StatValue.TLabel"), ("checked", "StatValueAccent.TLabel"),
                           ("total", "StatValue.TLabel")):
            cell = ttk.Frame(stats)
            cell.pack(side="right", padx=(22, 0))
            value = ttk.Label(cell, text="0", style=style, anchor="e")
            value.pack(anchor="e")
            ttk.Label(cell, text=t(f"stat_{key}"), style="StatCaption.TLabel").pack(anchor="e")
            self.stat_labels[key] = value
        self.filter_var.trace_add("write", lambda *_a: self._apply_filter())
        self.filter_entry.bind("<Escape>", lambda _e: self._clear_filter())
        self.filter_entry.bind("<Return>", lambda _e: self._focus_list())
        self.filter_entry.bind("<Down>", lambda _e: self._focus_list())
        root.bind("<Control-f>", lambda _e: self._focus_filter())
        root.bind("<Control-F>", lambda _e: self._focus_filter())

        # Table list ---------------------------------------------------------------
        frame = ttk.Frame(body)
        frame.grid(row=4, column=0, sticky="nsew")
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        self.tree = ttk.Treeview(frame, columns=COLUMNS, show="headings", selectmode="extended")
        for col in COLUMNS:
            self.tree.heading(col, text=t(f"col_{col}"), command=lambda c=col: self._sort(c),
                              anchor="center" if col == "check" else "w")
        self.tree.column("check", width=48, minwidth=48, stretch=False, anchor="center")
        self.tree.column("table", width=430, minwidth=180)
        self.tree.column("path", width=220, minwidth=80)
        self.tree.column("rom", width=110, minwidth=70)
        self.tree.column("status", width=400, minwidth=160)
        vsb = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        hsb = ttk.Scrollbar(frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        self.tree.grid(row=0, column=0, sticky="nsew")
        vsb.grid(row=0, column=1, sticky="ns", padx=(4, 0))
        hsb.grid(row=1, column=0, sticky="ew", pady=(4, 0))
        self.empty_label = ttk.Label(frame, text=t("empty_list"), style="Empty.TLabel", justify="center")
        self.tree.bind("<MouseWheel>", self._on_wheel)
        self.tree.bind("<Button-1>", self._on_click)
        self.tree.bind("<Double-1>", self._on_double_click)
        self.tree.bind("<space>", self._on_space)
        self.tree.bind("<KeyPress>", self._on_key)
        self.tree.bind("<Button-3>", self._on_right_click)
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._update_view_button())
        if sys.platform == "darwin":
            self.tree.bind("<Button-2>", self._on_right_click)

        self.menu = tk.Menu(root, tearoff=False)
        self.menu.add_command(label=t("menu_view"), command=self._view_selected)
        self.menu.add_command(label=t("menu_open_folder"), command=self._open_folder_selected)
        self.menu.add_separator()
        self.menu.add_command(label=t("menu_forget_found"), command=self._forget_found_selected)

        # Footer: legend; hint and progress --------------------------------------------
        footer = ttk.Frame(body)
        footer.grid(row=5, column=0, sticky="ew", pady=(10, 0))
        footer.columnconfigure(0, weight=1)
        legend = ttk.Frame(footer)
        legend.grid(row=0, column=0, columnspan=2, sticky="w")
        self.legend_labels = []
        for key in ("checked", "normal", "displays", "disabled"):
            label = ttk.Label(legend, text=" " + t(f"legend_{key}"), compound="left", style="Legend.TLabel")
            label.pack(side="left", padx=(0, 22))
            self.legend_labels.append((key, label))
        ttk.Label(footer, text=t("hint"), style="Muted.TLabel").grid(row=1, column=0, sticky="w", pady=(6, 0))
        prog = ttk.Frame(footer)
        prog.grid(row=1, column=1, sticky="e", pady=(6, 0))
        # Fixed width: long table names must not widen the window
        self.progress_label = ttk.Label(prog, text=t("ready"), style="Muted.TLabel", anchor="e", width=60)
        self.progress_label.pack(side="left", padx=(0, 10))
        self.progress = ttk.Progressbar(prog, mode="determinate", length=200)
        self.progress.pack(side="left")
        self._restyle()

    def _field_label(self, parent, row: int, text: str, hint: str | None) -> None:
        cell = ttk.Frame(parent)
        cell.grid(row=row, column=0, sticky="w", padx=(0, 16))
        ttk.Label(cell, text=text, style="Body.TLabel").pack(anchor="w")
        if hint:
            ttk.Label(cell, text=hint, style="Muted.TLabel").pack(anchor="w")

    def _restyle(self) -> None:
        """Colors that depend on the light / dark theme."""
        p = theme.current()
        self.palette = p
        self.tree.tag_configure("checked", background=p.row_checked, foreground=p.row_fg_checked or p.fg)
        self.tree.tag_configure("displays", background=p.row_displays, foreground=p.row_fg_displays or p.fg)
        self.tree.tag_configure("disabled", background=p.row_disabled, foreground=p.fg_disabled)
        self.tree.tag_configure("normal", background=p.row_normal, foreground=p.fg)
        colors = {"checked": (p.row_checked, p.mark_checked), "normal": (p.row_normal, p.mark_normal),
                  "displays": (p.row_displays, p.mark_displays), "disabled": (p.row_disabled, p.mark_disabled)}
        self.swatches = {}
        for key, label in self.legend_labels:
            self.swatches[key] = theme.swatch(*colors[key], size=18)
            label.configure(image=self.swatches[key])
        theme.style_title_bar(self.root, p.mode)
        self._draw_rainbow()

    def _draw_rainbow(self, _event=None) -> None:
        """Gradient line under the header (themes that have it)."""
        p = theme.current()
        if not p.rainbow:
            self.rainbow.grid_remove()
            return
        self.rainbow.grid()
        w = max(self.rainbow.winfo_width(), 2)
        self._rainbow_img = theme.gradient_line(w, 3)
        self.rainbow.delete("all")
        self.rainbow.configure(background=p.bg)
        self.rainbow.create_image(0, 0, image=self._rainbow_img, anchor="nw")

    def _change_theme(self) -> None:
        name = self.theme_var.get()
        self.settings.theme = name
        self.theme_btn.configure(text=t(f"theme_{name}"))
        theme.apply(self.root, name)
        self._restyle()
        for editor in list(self.editors):
            editor.restyle()
        self._save_settings()

    ###########################################################################
    # Settings

    def _browse_ini(self) -> None:
        initial = self.ini_var.get()
        path = filedialog.askopenfilename(
            parent=self.root, title=t("ini_path"),
            initialdir=os.path.dirname(initial) if initial else None,
            initialfile="DmdDevice.ini",
            filetypes=[(t("filetype_ini"), "*.ini"), (t("filetype_all"), "*.*")])
        if path:
            self.ini_var.set(os.path.normpath(path))
            self._save_settings()

    def _browse_dir(self) -> None:
        path = filedialog.askdirectory(parent=self.root, title=t("tables_dir"),
                                       initialdir=self.dir_var.get() or None, mustexist=True)
        if path:
            self.dir_var.set(os.path.normpath(path))
            self._save_settings()

    def _aspect_ratio(self) -> float:
        return ASPECTS[max(self.aspect_combo.current(), 0)][0]

    def _aspect_changed(self) -> None:
        self._save_settings()
        for iid in self.entries:
            self._render_row(iid)

    def _save_settings(self) -> None:
        self.settings.ini_path = self.ini_var.get().strip()
        self.settings.tables_dir = self.dir_var.get().strip()
        self.settings.aspect_ratio = self._aspect_ratio()
        self.settings.backup = bool(self.backup_var.get())
        try:
            self.settings.save()
        except OSError:
            pass  # settings are a convenience: never block the work

    ###########################################################################
    # Rows

    def _manual(self, e: TableEntry) -> ManualPosition | None:
        return self.settings.get_manual(e.b2s_path) if e.b2s_path else None

    def _found(self, iid: str) -> ManualPosition | None:
        """The found position, if it was found with the current aspect ratio."""
        found = self.found.get(iid)
        return found[0] if found is not None and found[1] == self._aspect_ratio() else None

    def _position(self, iid: str) -> ManualPosition | None:
        """The position to write: the manual one, else the found one."""
        return self._manual(self.entries[iid]) or self._found(iid)

    def _status_text(self, iid: str) -> str:
        if iid in self.status_override:
            return self.status_override[iid]
        e = self.entries[iid]
        kind = e.kind
        if kind is Kind.NO_B2S:
            return t("status_no_b2s")
        if kind is Kind.B2S_ERROR:
            code, _, detail = (e.b2s.error or "").partition(":")
            return t("status_b2s_error", error=error_text(code, detail))
        if kind is Kind.NO_DMD_IMAGE:
            return t("status_no_dmd_image")
        parts = []
        if kind is Kind.HAS_DISPLAYS:
            parts.append(t("status_has_displays"))
        if e.ini_section:
            parts.append(t("status_candidate", section=e.ini_section))
        elif kind is not Kind.HAS_DISPLAYS:
            if e.rom is None:
                parts.append(t("status_no_rom"))
            else:
                parts.append(t("status_other") if self.scanned_with_ini else t("status_other_no_ini"))
        manual = self._manual(e)
        found = self._found(iid)
        if manual is not None:
            r = manual.rect
            parts.append(t("status_manual", x=r.x, y=r.y, w=r.w, h=r.h))
        elif found is not None:
            r = found.rect
            parts.append(t("status_found", x=r.x, y=r.y, w=r.w, h=r.h))
        elif self.checked.get(iid):
            parts.append(t("status_no_position"))
        return " · ".join(parts)

    def _rel_path(self, e: TableEntry) -> str:
        """Folder of the table, relative to the scanned folder ('.' for the
        scanned folder itself)."""
        folder = os.path.dirname(e.vpx_path)
        try:
            return os.path.relpath(folder, self.scanned_dir) if self.scanned_dir else folder
        except ValueError:  # another drive
            return folder

    def _render_row(self, iid: str) -> None:
        e = self.entries[iid]
        if not e.selectable:
            mark, tag = DISABLED_MARK, "disabled"
        elif self.checked.get(iid):
            mark, tag = CHECKED_MARK, "checked"
        elif e.b2s.has_displays or iid in self.narrow:
            mark, tag = UNCHECKED_MARK, "displays"
        else:
            mark, tag = UNCHECKED_MARK, "normal"
        self.tree.item(iid, values=(mark, e.name, self._rel_path(e), e.rom or "—", self._status_text(iid)), tags=(tag,))

    def _populate(self, entries: list[TableEntry], checked: list[bool] | None = None,
                  statuses: list[str | None] | None = None, found: list[Found | None] | None = None,
                  narrow: list[bool] | None = None) -> None:
        """Fills the list: after a scan (default check marks), or from the saved session."""
        # All the rows, also those hidden by the filter (detached: not children of the root)
        self.tree.delete(*[iid for iid in self.entries if self.tree.exists(iid)])
        self.entries.clear()
        self.checked.clear()
        self.status_override.clear()
        self.found.clear()
        self.narrow.clear()
        for i, e in enumerate(entries):
            iid = f"t{i}"
            self.entries[iid] = e
            if found is not None and found[i] is not None and e.selectable:
                self.found[iid] = found[i]
            if narrow is not None and narrow[i]:
                self.narrow.add(iid)
            if checked is not None:
                self.checked[iid] = checked[i] and e.selectable
            else:
                # A table with a manual position is meant to be modified
                self.checked[iid] = e.selected_by_default or (e.selectable and self._manual(e) is not None)
            if statuses is not None and statuses[i]:
                self.status_override[iid] = statuses[i]
            self.tree.insert("", "end", iid=iid)
            self._render_row(iid)
        self._sort(self.sort_state[0], keep=True)
        self._refresh_summary()
        self._update_view_button()

    def _toggle(self, iids) -> None:
        if self._busy():
            return
        for iid in iids:
            if iid in self.entries and self.entries[iid].selectable:
                self.checked[iid] = not self.checked.get(iid, False)
                self._render_row(iid)
        self._refresh_summary()

    def _check_many(self, which: str) -> None:
        if self._busy():
            return
        for iid, e in self.entries.items():
            if not e.selectable or not self._matches(e):  # only the tables shown
                continue
            if which == "all":
                self.checked[iid] = True
            elif which == "none":
                self.checked[iid] = False
            else:
                self.checked[iid] = e.kind is Kind.CANDIDATE
            self._render_row(iid)
        self._refresh_summary()

    def _refresh_summary(self) -> None:
        checked = sum(1 for iid, v in self.checked.items() if v and self.entries[iid].selectable)
        manual = sum(1 for e in self.entries.values() if self._manual(e) is not None)
        for key, value in (("total", len(self.entries)), ("checked", checked), ("manual", manual)):
            self.stat_labels[key].configure(text=str(value))
        shown = sum(1 for e in self.entries.values() if self._matches(e))
        if self._filter_text() and self.entries:
            self.filter_info.configure(text=t("filter_count", shown=shown, total=len(self.entries)))
        else:
            self.filter_info.configure(text=t("filter_hint"))
        self._session_changed()
        if shown:
            self.empty_label.place_forget()
        else:
            self.empty_label.configure(text=t("empty_filter") if self.entries else t("empty_list"))
            self.empty_label.place(relx=0.5, rely=0.45, anchor="center")

    def _sort(self, col: str, keep: bool = False) -> None:
        prev_col, prev_desc = self.sort_state
        desc = prev_desc if keep else (not prev_desc if col == prev_col else False)
        self.sort_state = (col, desc)

        def key(iid: str):
            e = self.entries[iid]
            if col == "check":
                return (0 if self.checked.get(iid) else 1 if e.selectable else 2, e.name.lower())
            if col == "rom":
                return ((e.rom or "\uffff").lower(), e.name.lower())
            if col == "path":
                return (self._rel_path(e).lower(),)
            if col == "status":
                return (self._status_text(iid).lower(), e.name.lower())
            return (e.name.lower(),)

        self._layout_rows(sorted(self.entries, key=key, reverse=desc))
        self._session_changed()

    ###########################################################################
    # Session: the list as it is, saved on every change, loaded at start

    def _load_session(self) -> None:
        session = Session.load()
        if session is not None and session.entries:
            self.scanned_dir = session.tables_dir
            self.scanned_with_ini = session.with_ini
            self.scanned_at = session.scanned_at
            if session.sort_col in COLUMNS:
                self.sort_state = (session.sort_col, session.sort_desc)
            self.filter_var.set(session.filter)
            self._populate(session.entries, session.checked, session.statuses, session.found or None,
                           session.narrow or None)
            self.progress.configure(maximum=1, value=0)
            self.progress_label.configure(text=t("session_loaded", n=len(session.entries),
                                                 date=session.scanned_at or "?"))
        self._session_ready = True

    def _session_changed(self) -> None:
        """Saves the session shortly after a change (several changes in a row: one write)."""
        for editor in list(self.editors):  # its counter and buttons follow the list
            editor.refresh_table()
        if not self._session_ready:
            return
        if self._session_job is not None:
            self.root.after_cancel(self._session_job)
        self._session_job = self.root.after(400, self._write_session)

    def _write_session(self) -> None:
        self._session_job = None
        order = list(self.entries)
        queued = t("status_queued")
        session = Session(
            tables_dir=self.scanned_dir, with_ini=self.scanned_with_ini, scanned_at=self.scanned_at,
            entries=[self.entries[i] for i in order],
            checked=[bool(self.checked.get(i)) for i in order],
            # Not applied yet ("queued") is not a state to keep
            statuses=[None if self.status_override.get(i) == queued else self.status_override.get(i) for i in order],
            found=[self.found.get(i) for i in order],
            narrow=[i in self.narrow for i in order],
            sort_col=self.sort_state[0], sort_desc=self.sort_state[1], filter=self.filter_var.get())
        try:
            session.save()
        except OSError:
            pass  # the session is a convenience: never block the work

    ###########################################################################
    # Filter

    def _filter_text(self) -> str:
        return self.filter_var.get().strip().casefold()

    def _matches(self, e: TableEntry) -> bool:
        text = self._filter_text()
        return not text or text in e.name.casefold() or text in (e.rom or "").casefold()

    def _layout_rows(self, order: list[str]) -> None:
        """Show the rows matching the filter in the given order; hide (detach) the others."""
        index = 0
        hidden = []
        for iid in order:
            if self._matches(self.entries[iid]):
                self.tree.move(iid, "", index)
                index += 1
            else:
                hidden.append(iid)
        if hidden:
            self.tree.selection_remove(*[i for i in hidden if i in self.tree.selection()])
            self.tree.detach(*hidden)

    def _apply_filter(self) -> None:
        self._sort(self.sort_state[0], keep=True)
        self._refresh_summary()
        self._update_view_button()
        rows = self.tree.get_children()
        if rows:
            self.tree.see(self.tree.selection()[0] if self.tree.selection() else rows[0])

    def _clear_filter(self) -> str:
        self.filter_var.set("")
        return "break"

    def _focus_filter(self) -> str:
        self.filter_entry.focus_set()
        self.filter_entry.select_range(0, "end")
        return "break"

    def _focus_list(self) -> str:
        rows = self.tree.get_children()
        if rows:
            target = self.tree.focus() if self.tree.focus() in rows else rows[0]
            self._select_row(target)
        self.tree.focus_set()
        return "break"

    def _select_row(self, iid: str) -> None:
        self.tree.selection_set(iid)
        self.tree.focus(iid)
        self.tree.see(iid)

    ###########################################################################
    # Mouse / keyboard

    def _on_click(self, event) -> str | None:
        if self.tree.identify_region(event.x, event.y) == "cell" and self.tree.identify_column(event.x) == "#1":
            iid = self.tree.identify_row(event.y)
            if iid:
                self._toggle([iid])
                return "break"
        return None

    def _on_double_click(self, event) -> str | None:
        if self.tree.identify_region(event.x, event.y) == "cell" and self.tree.identify_column(event.x) != "#1":
            iid = self.tree.identify_row(event.y)
            if iid:
                self._toggle([iid])
                return "break"
        return None

    def _on_key(self, event) -> str | None:
        """Jump to the table whose name starts with the letters typed (as in Windows lists):
        a letter goes to the first table starting with it, the same letter again to the next one."""
        char = event.char
        if not char or not char.isprintable() or char == " " or event.state & _CTRL_ALT:
            return None
        rows = self.tree.get_children()
        if not rows:
            return "break"
        now = time.monotonic()
        prefix = (self._typeahead if now - self._typeahead_time < 1.0 else "") + char.casefold()
        self._typeahead_time = now
        names = {iid: self.entries[iid].name.casefold() for iid in rows}
        current = self.tree.focus()
        start = rows.index(current) if current in rows else -1
        self._typeahead = prefix
        if len(set(prefix)) == 1:
            # One letter, or the same one again: the next table starting with it after the
            # current one (cycling), or the first one if the current one does not start with it
            letter = prefix[0]
            if not names.get(current, "").startswith(letter):
                start = -1
            order = rows[start + 1:] + rows[:start + 1]
            match = next((iid for iid in order if names[iid].startswith(letter)), None)
        else:
            # Several letters typed quickly: the first table starting with them
            match = next((iid for iid in rows if names[iid].startswith(prefix)), None)
        if match:
            self._select_row(match)
        return "break"

    def _on_wheel(self, event) -> str:
        """Scrolls as many rows as Windows asks per wheel notch (3 by
        default), one row at a time so the movement looks continuous."""
        rows = self._wheel_rest - event.delta * _wheel_lines() / 120
        whole = int(rows)
        self._wheel_rest = rows - whole
        if whole:
            # Changing direction drops what was left in the other one
            if self._scroll_pending and (self._scroll_pending > 0) != (whole > 0):
                self._scroll_pending = 0
            self._scroll_pending += whole
            if self._scroll_job is None:
                self._scroll_step()
        return "break"

    def _scroll_step(self) -> None:
        pending = self._scroll_pending
        if not pending:
            self._scroll_job = None
            return
        # One row per step; faster when many rows are waiting (fast wheel)
        count = max(1, abs(pending) // 4)
        step = count if pending > 0 else -count
        before = self.tree.yview()
        self.tree.yview_scroll(step, "units")
        if self.tree.yview() == before:  # top or bottom reached
            self._scroll_pending = 0
            self._scroll_job = None
            return
        self._scroll_pending -= step
        self._scroll_job = self.root.after(12, self._scroll_step)

    def _on_space(self, _event) -> str:
        self._toggle(self.tree.selection())
        return "break"

    def _on_right_click(self, event) -> None:
        iid = self.tree.identify_row(event.y)
        if not iid:
            return
        self.tree.selection_set(iid)
        self.tree.focus(iid)
        self.menu.entryconfigure(0, state="normal" if self._can_view(self.entries[iid]) else "disabled")
        self.menu.entryconfigure(3, state="normal" if iid in self.found and not self._busy() else "disabled")
        self.menu.tk_popup(event.x_root, event.y_root)

    def _forget_found_selected(self) -> None:
        """Drops the found position: 'Find DMD positions' will search it again."""
        iid = self._selected_iid()
        if iid is None or self._busy() or self.found.pop(iid, None) is None:
            return
        self._render_row(iid)
        self._refresh_summary()

    def _selected_iid(self) -> str | None:
        sel = self.tree.selection()
        return sel[0] if len(sel) == 1 else None

    @staticmethod
    def _viewable(e: TableEntry) -> bool:
        """Has a score view image to show in the editor."""
        return e.b2s_path is not None and e.b2s.has_dmd_image and not e.b2s.error

    def _can_view(self, e: TableEntry) -> bool:
        return self._viewable(e) and not self._busy()

    def _update_view_button(self) -> None:
        iid = self._selected_iid()
        ok = iid is not None and self._can_view(self.entries[iid])
        self.view_btn.configure(state="normal" if ok else "disabled")

    def _open_folder_selected(self) -> None:
        iid = self._selected_iid()
        if iid is None:
            return
        folder = os.path.dirname(self.entries[iid].vpx_path)
        try:
            if sys.platform == "win32":
                os.startfile(folder)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            else:
                subprocess.Popen(["xdg-open", folder])
        except OSError as err:
            messagebox.showerror(t("err_title"), str(err), parent=self.root)

    ###########################################################################
    # Position editor

    def _view_selected(self) -> None:
        iid = self._selected_iid()
        if iid is None or not self._can_view(self.entries[iid]):
            messagebox.showinfo(t("app_title"), t("err_select_table"), parent=self.root)
            return
        if self.editors:  # one editor: it moves to this table
            next(iter(self.editors)).go_to(iid)
            return
        editor = PositionEditor(self.root, _EditorNav(self), iid)
        self.editors.add(editor)

    ###########################################################################
    # Background work

    def _busy(self) -> bool:
        return self.running

    def _set_busy(self, busy: bool) -> None:
        self.running = busy
        state = "disabled" if busy else "normal"
        for w in (self.scan_btn, self.find_btn, self.apply_btn, self.all_btn, self.none_btn, self.cand_btn, self.ini_btn,
                  self.ini_clear_btn, self.dir_btn, self.ini_entry, self.dir_entry, self.backup_check):
            w.configure(state=state)
        self.aspect_combo.configure(state="disabled" if busy else "readonly")
        self.cancel_btn.configure(state="normal" if busy else "disabled")
        self._update_view_button()

    def _start(self, target, *args) -> None:
        self.stop_event.clear()
        self._set_busy(True)
        self.worker = threading.Thread(target=target, args=args, daemon=True)
        self.worker.start()

    def _cancel(self) -> None:
        self.stop_event.set()
        self.cancel_btn.configure(state="disabled")

    def _poll_events(self) -> None:
        try:
            while True:
                event = self.events.get_nowait()
                getattr(self, f"_ev_{event[0]}")(*event[1:])
        except queue.Empty:
            pass
        self.root.after(80, self._poll_events)

    def _on_close(self) -> None:
        if self._busy():
            if not messagebox.askyesno(t("cancel"), t("quit_busy"), parent=self.root):
                return
            self.stop_event.set()
        self._save_settings()
        if self._session_job is not None:
            self.root.after_cancel(self._session_job)
            self._write_session()
        self.root.destroy()

    # Scan ---------------------------------------------------------------------

    def _scan(self) -> None:
        if self._busy():
            messagebox.showinfo(t("app_title"), t("busy"), parent=self.root)
            return
        tables_dir = self.dir_var.get().strip()
        if not tables_dir or not os.path.isdir(tables_dir):
            messagebox.showerror(t("err_title"), t("err_no_tables_dir"), parent=self.root)
            return
        has_data = bool(self.entries or self.settings.manual_positions)
        if has_data and not messagebox.askyesno(t("rescan_title"), t("rescan_confirm"), parent=self.root,
                                                icon="warning", default="no"):
            return
        for editor in list(self.editors):  # the list is replaced: the editor goes with it
            editor.close()
        if self.editors:
            return  # unsaved changes kept
        ini = None
        ini_path = self.ini_var.get().strip()
        if ini_path:  # optional: without it no table is checked automatically
            if os.path.isdir(ini_path):
                ini_path = os.path.join(ini_path, "DmdDevice.ini")
            if os.path.isfile(ini_path):
                try:
                    ini = DmdDeviceIni.load(ini_path)
                except OSError as e:
                    messagebox.showerror(t("err_title"), t("err_ini_read", error=e), parent=self.root)
                    return
            elif not messagebox.askyesno(t("err_title"), t("err_ini_missing", path=ini_path), parent=self.root):
                return
        self._reset_all()
        self._save_settings()
        self.progress.configure(value=0, maximum=1)
        self.progress_label.configure(text=t("listing"))
        self._start(self._scan_worker, tables_dir, ini)

    def _reset_all(self) -> None:
        """A new scan starts from scratch, as on the first run: the list, check marks, statuses,
        found and manual positions are dropped (the folders and options are kept)."""
        self.settings.manual_positions.clear()
        self.filter_var.set("")
        self._populate([])

    def _scan_worker(self, tables_dir: str, ini: DmdDeviceIni | None) -> None:
        try:
            tables = find_tables(tables_dir)
            n = len(tables)
            entries = scan_tables(tables, ini,
                                  progress=lambda i, name: self.events.put(("scan_progress", i, n, name)),
                                  should_stop=self.stop_event.is_set)
            self.events.put(("scan_done", tables_dir, ini is not None, entries, self.stop_event.is_set()))
        except Exception as e:  # report, never leave the UI busy
            self.events.put(("failed", f"{type(e).__name__}: {e}"))

    def _ev_scan_progress(self, i: int, n: int, name: str) -> None:
        self.progress.configure(maximum=max(n, 1), value=i)
        self.progress_label.configure(text=t("scanning", i=i + 1, n=n, name=_short(name)))

    def _ev_scan_done(self, tables_dir: str, with_ini: bool, entries: list[TableEntry], cancelled: bool) -> None:
        self.scanned_dir = tables_dir
        self.scanned_with_ini = with_ini
        self.scanned_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        self._set_busy(False)
        self._populate(entries)
        self.progress.configure(maximum=max(len(entries), 1), value=len(entries))
        if cancelled:
            text = t("scan_cancelled")
        else:
            text = t("scan_done" if with_ini else "scan_done_no_ini", n=len(entries))
        self.progress_label.configure(text=text)

    def _ev_failed(self, message: str) -> None:
        self._set_busy(False)
        self._clear_queued()
        self.progress_label.configure(text=t("ready"))
        messagebox.showerror(t("err_title"), message, parent=self.root)

    # Find DMD positions ---------------------------------------------------------

    def _find(self) -> None:
        if self._busy():
            messagebox.showinfo(t("app_title"), t("busy"), parent=self.root)
            return
        items = [iid for iid, v in self.checked.items() if v and self.entries[iid].selectable]
        if not items:
            messagebox.showinfo(t("app_title"), t("err_none_checked"), parent=self.root)
            return
        # A table that already has a position (found, or set by hand) is not searched again
        todo = [iid for iid in items if self._position(iid) is None]
        skipped = len(items) - len(todo)
        if not todo:
            messagebox.showinfo(t("find_title"), t("find_nothing", n=skipped), parent=self.root)
            return
        replacing = sum(1 for iid in todo if self.entries[iid].b2s.has_displays)
        n_hidden = sum(1 for iid in todo if not self._matches(self.entries[iid]))
        text = t("find_confirm", n=len(todo),
                 displays=t("find_displays", n=replacing) if replacing else "",
                 skipped=t("find_skipped", n=skipped) if skipped else "",
                 hidden=t("confirm_hidden", n=n_hidden) if n_hidden else "")
        if not messagebox.askyesno(t("find_title"), text, parent=self.root):
            return
        self._save_settings()
        for iid in todo:
            self.status_override[iid] = t("status_queued")
            self._render_row(iid)
        self.progress.configure(maximum=len(todo), value=0)
        aspect = self._aspect_ratio()
        self._find_aspect = aspect
        self._find_narrow = 0
        jobs = [(iid, self.entries[iid].name, (self.entries[iid].b2s_path, aspect)) for iid in todo]
        self._start(self._pool_worker, find_position, jobs, "found", "find_done", FindResult)

    def _ev_found(self, iid: str, name: str, result: FindResult, done: int, n: int) -> None:
        self.progress.configure(value=done)
        self.progress_label.configure(text=t("finding", i=done, n=n, name=_short(name)))
        if iid not in self.entries:
            return
        if result.error_code:
            self.status_override[iid] = t("status_find_failed", error=error_text(result.error_code, result.error_detail))
            if result.error_code == "too_narrow":
                # Most likely not the DMD: unchecked, and shown in red
                self.checked[iid] = False
                self.narrow.add(iid)
                self._find_narrow += 1
        else:
            self.found[iid] = (result.position, self._find_aspect)
            self.narrow.discard(iid)
            self.status_override.pop(iid, None)
        self._render_row(iid)
        self._refresh_summary()

    def _ev_find_done(self, ok: int, failed: int, errors: list[tuple[str, str]], cancelled: bool) -> None:
        self._set_busy(False)
        self._clear_queued()
        summary = t("find_cancelled" if cancelled else "find_done", ok=ok, failed=failed)
        self.progress_label.configure(text=summary)
        extra = ""
        if errors:
            extra = "\n\n" + t("find_errors_hint")
            if self._find_narrow:
                extra += "\n" + t("find_narrow_hint", n=self._find_narrow)
        self._show_result(summary, errors, extra=extra)

    # Apply --------------------------------------------------------------------

    def _apply(self) -> None:
        if self._busy():
            messagebox.showinfo(t("app_title"), t("busy"), parent=self.root)
            return
        items = [iid for iid, v in self.checked.items() if v and self.entries[iid].selectable]
        if not items:
            messagebox.showinfo(t("app_title"), t("err_none_checked"), parent=self.root)
            return
        missing = sorted((iid for iid in items if self._position(iid) is None),
                         key=lambda i: self.entries[i].name.lower())
        if missing:
            names = [f"• {self.entries[i].name}" for i in missing[:15]]
            if len(missing) > 15:
                names.append(t("result_more", n=len(missing) - 15))
            messagebox.showwarning(t("missing_title"), t("missing_positions", n=len(missing), names="\n".join(names)),
                                   parent=self.root)
            return
        replacing = sum(1 for iid in items if self.entries[iid].b2s.has_displays)
        manuals = {iid: self._manual(self.entries[iid]) for iid in items}
        n_manual = sum(1 for m in manuals.values() if m is not None)
        n_hidden = sum(1 for iid in items if not self._matches(self.entries[iid]))
        backup = bool(self.backup_var.get())
        text = t("confirm_apply", n=len(items),
                 replace=t("confirm_replace", n=replacing) if replacing else "",
                 manual=(t("confirm_manual", n=n_manual) if n_manual else "")
                 + (t("confirm_hidden", n=n_hidden) if n_hidden else ""),
                 backup=t("confirm_backup_on") if backup else t("confirm_backup_off"))
        if not messagebox.askyesno(t("confirm_title"), text, parent=self.root,
                                   icon="warning" if not backup else "question"):
            return
        self._save_settings()
        for iid in items:
            self.status_override[iid] = t("status_queued")
            self._render_row(iid)
        self.progress.configure(maximum=len(items), value=0)
        self._job_manual = {iid: manuals[iid] is not None for iid in items}
        # Always the position already known (manual or found): nothing is detected here
        jobs = [(iid, self.entries[iid].name, (self.entries[iid].b2s_path, self._aspect_ratio(), backup,
                                               manuals[iid] or self._found(iid)))
                for iid in items]
        self._start(self._pool_worker, process_b2s, jobs, "applied", "apply_done", ApplyResult)

    def _pool_worker(self, fn, jobs, event: str, done_event: str, result_cls) -> None:
        """Runs fn(*args) for each (iid, name, args) job in worker processes,
        posting (event, iid, name, result, done, n) for each one and
        (done_event, ok, failed, errors, cancelled) at the end."""
        ok = failed = done = 0
        errors: list[tuple[str, str]] = []
        n = len(jobs)
        try:
            with concurrent.futures.ProcessPoolExecutor(max_workers=min(_max_workers(), n)) as pool:
                futures = {pool.submit(fn, *args): (iid, name) for iid, name, args in jobs}
                pending = set(futures)
                while pending:
                    finished, pending = concurrent.futures.wait(pending, timeout=0.2,
                                                                return_when=concurrent.futures.FIRST_COMPLETED)
                    for fut in finished:
                        iid, name = futures[fut]
                        done += 1
                        try:
                            result = fut.result()
                        except Exception as e:  # worker crashed
                            result = result_cls(path="", error_code="unexpected", error_detail=f"{type(e).__name__}: {e}")
                        if result.error_code:
                            failed += 1
                            errors.append((name, error_text(result.error_code, result.error_detail)))
                        else:
                            ok += 1
                        self.events.put((event, iid, name, result, done, n))
                    if self.stop_event.is_set():
                        # Pending ones are dropped; running ones finish (their writes are atomic)
                        for fut in pending:
                            fut.cancel()
                        pending = {f for f in pending if not f.cancelled()}
        except Exception as e:
            self.events.put(("failed", f"{type(e).__name__}: {e}"))
            return
        self.events.put((done_event, ok, failed, errors, self.stop_event.is_set()))

    def _ev_applied(self, iid: str, name: str, result: ApplyResult, done: int, n: int) -> None:
        is_manual = self._job_manual.get(iid, False)
        self.progress.configure(value=done)
        self.progress_label.configure(text=t("applying", i=done, n=n, name=_short(name)))
        e = self.entries.get(iid)
        if e is None:
            return
        if result.error_code:
            if result.error_code == "manual_mismatch" and not is_manual:
                self.found.pop(iid, None)  # the image changed since: it has to be found again
            self.status_override[iid] = t("status_failed", error=error_text(result.error_code, result.error_detail))
        else:
            r = result.rect
            e.b2s.has_displays = True
            self.checked[iid] = False
            self.status_override[iid] = t("status_done_manual" if is_manual else "status_done", x=r.x, y=r.y, w=r.w, h=r.h)
        self._render_row(iid)
        self._refresh_summary()

    def _clear_queued(self) -> None:
        """Rows never started (cancelled) get their normal status back."""
        for iid, text in list(self.status_override.items()):
            if text == t("status_queued"):
                del self.status_override[iid]
                self._render_row(iid)

    def _ev_apply_done(self, ok: int, failed: int, errors: list[tuple[str, str]], cancelled: bool) -> None:
        self._set_busy(False)
        for editor in self.editors:  # the files changed
            editor.clear_cache()
        self._clear_queued()
        summary = t("apply_cancelled" if cancelled else "apply_done", ok=ok, failed=failed)
        self.progress_label.configure(text=summary)
        self._show_result(summary, errors)

    def _show_result(self, summary: str, errors: list[tuple[str, str]], extra: str = "") -> None:
        if errors:
            lines = [f"• {name}: {err}" for name, err in errors[:15]]
            if len(errors) > 15:
                lines.append(t("result_more", n=len(errors) - 15))
            summary += "\n\n" + t("result_errors") + "\n" + "\n".join(lines) + extra
            messagebox.showwarning(t("result_title"), summary, parent=self.root)
        else:
            messagebox.showinfo(t("result_title"), summary, parent=self.root)


class _EditorNav:
    """The editor's view of the main list: the tables that can be shown, in the
    list's order and with its filter, and what saving in the editor does."""

    def __init__(self, app: App):
        self.app = app

    def _keys(self) -> list[str]:
        a = self.app
        return [iid for iid in a.tree.get_children("") if a._viewable(a.entries[iid])]

    def table(self, key: str) -> EditorTable | None:
        a = self.app
        e = a.entries.get(key)
        if e is None or not a._viewable(e):
            return None
        keys = self._keys()
        return EditorTable(key, e.name, e.b2s_path, a._manual(e), a._found(key), bool(a.checked.get(key)),
                           keys.index(key) + 1 if key in keys else 0, len(keys))

    def step(self, key: str, delta: int) -> str | None:
        keys = self._keys()
        if key in keys:
            j = keys.index(key) + delta
            return keys[j] if 0 <= j < len(keys) else None
        if not keys:
            return None
        return keys[0] if delta > 0 else keys[-1]  # hidden by the filter: start from an end

    def aspect_ratio(self) -> float:
        return self.app._aspect_ratio()

    def _changed(self, key: str, checked: bool | None) -> None:
        a = self.app
        a.status_override.pop(key, None)
        if checked is not None:
            a.checked[key] = checked
        a._render_row(key)
        a._refresh_summary()

    def save_manual(self, key: str, position: ManualPosition) -> None:
        a = self.app
        a.settings.set_manual(a.entries[key].b2s_path, position)
        a._save_settings()
        a.narrow.discard(key)
        self._changed(key, True)  # saved to be applied

    def save_auto(self, key: str, position: ManualPosition) -> None:
        """The automatic position, accepted as it is: kept as found, not as manual."""
        a = self.app
        a.found[key] = (position, a._aspect_ratio())
        a.narrow.discard(key)
        self._changed(key, True)

    def reset_manual(self, key: str) -> None:
        a = self.app
        a.settings.clear_manual(a.entries[key].b2s_path)
        a._save_settings()
        self._changed(key, None)

    def remove(self, key: str) -> None:
        """No DMD for this table: forget its positions and uncheck it."""
        a = self.app
        a.settings.clear_manual(a.entries[key].b2s_path)
        a._save_settings()
        a.found.pop(key, None)
        a.narrow.discard(key)
        self._changed(key, False)

    def shown(self, key: str) -> None:
        """The main list follows the editor."""
        tree = self.app.tree
        if tree.exists(key) and tree.parent(key) == "" and key in tree.get_children(""):
            tree.selection_set(key)
            tree.focus(key)
            tree.see(key)

    def closed(self) -> None:
        self.app.editors.clear()


def ensure_tcl_tk() -> None:
    """Python 3.13.0 on Windows can't find Tcl/Tk from a virtual environment
    ("Can't find a usable init.tcl"): point it to the base installation."""
    if sys.platform != "win32" or sys.prefix == sys.base_prefix or getattr(sys, "frozen", False):
        return
    base = os.path.join(sys.base_prefix, "tcl")
    for var, name, marker in (("TCL_LIBRARY", "tcl8.6", "init.tcl"), ("TK_LIBRARY", "tk8.6", "tk.tcl")):
        path = os.path.join(base, name)
        if var not in os.environ and os.path.isfile(os.path.join(path, marker)):
            os.environ[var] = path


def main() -> None:
    ensure_tcl_tk()
    if sys.platform == "win32":
        try:  # crisp text on high DPI screens (must be set before the window exists)
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    if sys.platform == "win32":
        try:  # own taskbar entry and icon, not Python's
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("B2S.DMD.Placer")
        except Exception:
            pass
    root = tk.Tk()
    try:
        icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.png")
        root.iconphoto(True, tk.PhotoImage(master=root, file=icon))
    except tk.TclError:
        pass
    App(root)
    root.mainloop()
