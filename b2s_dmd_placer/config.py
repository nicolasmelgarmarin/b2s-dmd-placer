# SPDX-License-Identifier: GPL-3.0-or-later
"""Persistent settings, stored as JSON in the user's configuration folder."""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field, fields

from .b2s_file import ManualPosition
from .detect import Rect

APP_DIR_NAME = "B2S-DMD-Placer"


def config_dir() -> str:
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, APP_DIR_NAME)


def path_key(path: str) -> str:
    """Key of a .directb2s in the manual positions (case and separator
    insensitive on Windows)."""
    return os.path.normcase(os.path.abspath(path))


@dataclass
class Settings:
    ini_path: str = ""
    tables_dir: str = ""
    aspect_ratio: float = 4.0
    backup: bool = True
    theme: str = "system"  # system, light, dark or blue
    # path_key(.directb2s) -> {"x", "y", "w", "h", "image_w", "image_h"}
    manual_positions: dict = field(default_factory=dict)

    @classmethod
    def load(cls, path: str | None = None) -> "Settings":
        path = path or os.path.join(config_dir(), "config.json")
        try:
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, ValueError):
            return cls()
        settings = cls()
        if not isinstance(raw, dict):
            return settings
        for fld in fields(cls):
            if fld.name not in raw:
                continue
            value, default = raw[fld.name], getattr(settings, fld.name)
            if isinstance(default, float) and isinstance(value, int) and not isinstance(value, bool):
                value = float(value)
            if type(value) is type(default):
                setattr(settings, fld.name, value)
        if settings.theme not in ("system", "light", "dark", "blue"):
            settings.theme = "system"
        # Drop malformed manual positions
        settings.manual_positions = {k: v for k, v in settings.manual_positions.items()
                                     if _manual_from_json(v) is not None}
        return settings

    def save(self, path: str | None = None) -> None:
        path = path or os.path.join(config_dir(), "config.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(asdict(self), f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)

    # Manual positions -------------------------------------------------------

    def get_manual(self, b2s_path: str) -> ManualPosition | None:
        return _manual_from_json(self.manual_positions.get(path_key(b2s_path)))

    def set_manual(self, b2s_path: str, manual: ManualPosition) -> None:
        r = manual.rect
        self.manual_positions[path_key(b2s_path)] = {
            "x": r.x, "y": r.y, "w": r.w, "h": r.h, "image_w": manual.image_w, "image_h": manual.image_h}

    def clear_manual(self, b2s_path: str) -> None:
        self.manual_positions.pop(path_key(b2s_path), None)


def _manual_from_json(value) -> ManualPosition | None:
    keys = ("x", "y", "w", "h", "image_w", "image_h")
    if not isinstance(value, dict) or not all(isinstance(value.get(k), int) and not isinstance(value.get(k), bool) for k in keys):
        return None
    if value["w"] <= 0 or value["h"] <= 0 or value["image_w"] <= 0 or value["image_h"] <= 0:
        return None
    return ManualPosition(Rect(value["x"], value["y"], value["w"], value["h"]), value["image_w"], value["image_h"])
