# SPDX-License-Identifier: GPL-3.0-or-later
"""The table list of the last session (scan results, check marks, statuses),
kept so that the application starts where it was left without scanning again."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from .b2s_file import ManualPosition
from .config import _manual_from_json, config_dir
from .scanner import B2SInfo, TableEntry

# A DMD position found by "Find DMD positions": the area, with the image size,
# and the aspect ratio the detection used
Found = tuple[ManualPosition, float]

VERSION = 1


def session_path() -> str:
    return os.path.join(config_dir(), "session.json")


@dataclass
class Session:
    tables_dir: str = ""
    with_ini: bool = False
    scanned_at: str = ""                 # ISO date and time of the scan
    entries: list[TableEntry] = field(default_factory=list)
    checked: list[bool] = field(default_factory=list)
    statuses: list[str | None] = field(default_factory=list)  # status shown instead of the computed one
    found: list[Found | None] = field(default_factory=list)
    narrow: list[bool] = field(default_factory=list)  # found area too small (unchecked, red)
    sort_col: str = "table"
    sort_desc: bool = False
    filter: str = ""

    def save(self, path: str | None = None) -> None:
        path = path or session_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tables = []
        found_list = self.found or [None] * len(self.entries)
        narrow_list = self.narrow or [False] * len(self.entries)
        for e, checked, status, found, narrow in zip(self.entries, self.checked, self.statuses, found_list,
                                                     narrow_list):
            tables.append({
                "name": e.name, "vpx_path": e.vpx_path, "b2s_path": e.b2s_path,
                "rom": e.rom, "ini_section": e.ini_section,
                "has_dmd_image": e.b2s.has_dmd_image, "has_displays": e.b2s.has_displays, "b2s_error": e.b2s.error,
                "checked": checked, "status": status, "found": _found_to_json(found),
                "narrow": narrow,
            })
        data = {"version": VERSION, "tables_dir": self.tables_dir, "with_ini": self.with_ini,
                "scanned_at": self.scanned_at, "sort": [self.sort_col, self.sort_desc],
                "filter": self.filter, "tables": tables}
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)  # atomic: a crash never leaves a half written session

    @classmethod
    def load(cls, path: str | None = None) -> "Session | None":
        """The saved session, or None when there is none or it can't be read."""
        path = path or session_path()
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return None
        try:
            if not isinstance(data, dict) or data.get("version") != VERSION:
                return None
            s = cls(tables_dir=str(data.get("tables_dir", "")), with_ini=bool(data.get("with_ini", False)),
                    scanned_at=str(data.get("scanned_at", "")), filter=str(data.get("filter", "")))
            sort = data.get("sort")
            if isinstance(sort, list) and len(sort) == 2 and isinstance(sort[0], str):
                s.sort_col, s.sort_desc = sort[0], bool(sort[1])
            for item in data.get("tables", []):
                if not isinstance(item.get("name"), str) or not isinstance(item.get("vpx_path"), str):
                    continue
                b2s_path = item.get("b2s_path")
                e = TableEntry(name=item["name"], vpx_path=item["vpx_path"],
                               b2s_path=b2s_path if isinstance(b2s_path, str) else None,
                               rom=_opt_str(item.get("rom")), ini_section=_opt_str(item.get("ini_section")),
                               b2s=B2SInfo(has_dmd_image=bool(item.get("has_dmd_image")),
                                           has_displays=bool(item.get("has_displays")),
                                           error=_opt_str(item.get("b2s_error"))))
                s.entries.append(e)
                s.checked.append(bool(item.get("checked")))
                s.statuses.append(_opt_str(item.get("status")))
                s.found.append(_found_from_json(item.get("found")))
                s.narrow.append(item.get("narrow") is True)
        except (AttributeError, TypeError):
            return None
        return s


def _opt_str(value) -> str | None:
    return value if isinstance(value, str) else None


def _found_to_json(found: Found | None) -> dict | None:
    if found is None:
        return None
    pos, aspect = found
    r = pos.rect
    return {"x": r.x, "y": r.y, "w": r.w, "h": r.h, "image_w": pos.image_w, "image_h": pos.image_h,
            "aspect": aspect}


def _found_from_json(value) -> Found | None:
    pos = _manual_from_json(value)
    aspect = value.get("aspect") if isinstance(value, dict) else None
    if pos is None or not isinstance(aspect, (int, float)) or isinstance(aspect, bool) or aspect <= 0:
        return None
    return pos, float(aspect)
