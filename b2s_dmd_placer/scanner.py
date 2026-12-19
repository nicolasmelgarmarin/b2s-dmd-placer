# SPDX-License-Identifier: GPL-3.0-or-later
"""Table scanning: finds the .vpx tables, their .directb2s backglass, the ROM
each table uses and whether the ROM has a virtual DMD position in
DmdDevice.ini."""

from __future__ import annotations

import mmap
import os
import re
import struct
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Iterable

try:
    import olefile
except ImportError:  # pragma: no cover - olefile is a declared dependency
    olefile = None


###############################################################################
# ROM name from the table script

# The script of a .vpx is stored, uncompressed, in the 'CODE' record of the
# GameStg/GameData stream: a 4-byte tag length (4), the tag, a 4-byte script
# length and the script itself.
_CODE_TAG = b"\x04\x00\x00\x00CODE"

_ROM_PATTERNS = [
    # Const cGameName = "afm_113b" (the usual VPinMAME table template)
    re.compile(r'\bcGameName\s*=\s*"([^"]+)"', re.IGNORECASE),
    # Controller.GameName = "afm_113b"
    re.compile(r'\.GameName\s*=\s*"([^"]+)"', re.IGNORECASE),
    # GameName = "afm_113b"
    re.compile(r'\bGameName\s*=\s*"([^"]+)"', re.IGNORECASE),
]


def strip_vbs_comment(line: str) -> str:
    """Removes a VBScript comment (' or REM) from a script line, ignoring
    quotes inside string literals."""
    stripped = line.lstrip()
    if stripped[:4].lower() == "rem " or stripped.lower() == "rem":
        return ""
    in_string = False
    for i, c in enumerate(line):
        if c == '"':
            in_string = not in_string
        elif c == "'" and not in_string:
            return line[:i]
    return line


def rom_from_script(script: str) -> str | None:
    """Returns the ROM name set by a table script, or None. Commented lines
    (alternative ROMs such as 'Const cGameName = "acd_170hc" 'Color Rom) are
    ignored; the first active assignment wins."""
    lines = [strip_vbs_comment(line) for line in script.splitlines()]
    for pattern in _ROM_PATTERNS:
        for line in lines:
            m = pattern.search(line)
            if m and m.group(1).strip():
                return m.group(1).strip()
    return None


def _script_from_game_data(data: bytes) -> str | None:
    i = data.find(_CODE_TAG)
    if i < 0 or i + len(_CODE_TAG) + 4 > len(data):
        return None
    start = i + len(_CODE_TAG) + 4
    (length,) = struct.unpack_from("<i", data, i + len(_CODE_TAG))
    if length < 0 or start + length > len(data):
        return None
    return data[start:start + length].decode("latin-1")


def _scan_raw_file(path: str) -> str | None:
    """Fallback: searches the assignments directly in the file bytes."""
    pattern = re.compile(rb'(?im)^[^\r\n\']*?\bc?GameName\s*=\s*"[^"\r\n]+"[^\r\n]*')
    with open(path, "rb") as f:
        try:
            mm = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        except ValueError:  # empty file
            return None
        with mm:
            lines = [m.group(0).decode("latin-1") for m in pattern.finditer(mm)]
    return rom_from_script("\n".join(lines)) if lines else None


def read_vpx_script(path: str) -> str | None:
    """Returns the VBScript of a .vpx table, or None if it can't be found."""
    if olefile is None or not olefile.isOleFile(path):
        return None
    with olefile.OleFileIO(path) as ole:
        if not ole.exists("GameStg/GameData"):
            return None
        data = ole.openstream("GameStg/GameData").read()
    return _script_from_game_data(data)


def read_vpx_rom(path: str) -> str | None:
    """Returns the ROM name of a .vpx table (None for tables without ROM)."""
    try:
        script = read_vpx_script(path)
    except Exception:
        script = None
    if script is not None:
        return rom_from_script(script)
    return _scan_raw_file(path)


###############################################################################
# DmdDevice.ini

# Global sections of DmdDevice.ini, never a game
GLOBAL_SECTIONS = {
    "global", "virtualdmd", "virtualalphanumeric", "alphanumeric", "pindmd1", "pindmd2", "pindmd3",
    "pin2dmd", "pixelcade", "zedmd", "zedmdhd", "zedmdwifi", "zedmdhdwifi", "video", "gif",
    "networkstream", "browserstream", "vpdbstream", "pinup", "rawoutput", "colorization",
}

POSITION_KEYS = ("virtualdmd left", "virtualdmd top", "virtualdmd width", "virtualdmd height")


class DmdDeviceIni:
    """Game sections of a DmdDevice.ini. Section and key names are case
    insensitive, as in dmdext."""

    def __init__(self, sections: dict[str, tuple[str, dict[str, str]]]):
        # lower case name -> (name as written, {lower case key: value})
        self._sections = sections

    @classmethod
    def load(cls, path: str) -> "DmdDeviceIni":
        with open(path, "rb") as f:
            raw = f.read()
        for encoding in ("utf-8-sig", "cp1252", "latin-1"):
            try:
                text = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        return cls.parse(text)

    @classmethod
    def parse(cls, text: str) -> "DmdDeviceIni":
        sections: dict[str, tuple[str, dict[str, str]]] = {}
        current: dict[str, str] | None = None
        for line in text.splitlines():
            line = line.strip()
            if not line or line[0] in ";#":
                continue
            if line.startswith("[") and "]" in line:
                name = line[1:line.index("]")].strip()
                current = sections.setdefault(name.lower(), (name, {}))[1]
            elif current is not None and "=" in line:
                key, value = line.split("=", 1)
                current[key.strip().lower()] = value.strip()
        return cls(sections)

    def game_sections(self) -> list[str]:
        return [name for low, (name, _) in self._sections.items() if low not in GLOBAL_SECTIONS]

    def has_position(self, section: str) -> bool:
        entry = self._sections.get(section.lower())
        return entry is not None and section.lower() not in GLOBAL_SECTIONS and any(k in entry[1] for k in POSITION_KEYS)

    def find_section(self, rom: str | None, table_name: str) -> str | None:
        """Returns the name of the game section with a virtual DMD position
        matching the table: by ROM name first, then by table name (dmdext
        names the section after the table for tables without ROM, e.g.
        '[JAWS (Original 2013)]' for 'JAWS (Original 2013) v1.2.vpx')."""
        if rom and self.has_position(rom):
            return self._sections[rom.lower()][0]
        low_table = table_name.lower()
        if self.has_position(table_name):
            return self._sections[low_table][0]
        for low, (name, _) in self._sections.items():
            # Only table-like names (with a '(Manufacturer Year)' part) are
            # matched as prefixes, so that short ROM-like names never are
            if "(" in low and low_table.startswith(low) and self.has_position(name):
                return name
        return None


###############################################################################
# .directb2s inspection

# A <DMD> display on the score view (the plugin's <Displays> section); backglass ones don't count
# (as the plugin reads it: attribute name as is, value in any case)
_SCORE_VIEW_DMD_RE = re.compile(rb"""<DMD\b[^>]*?\bTarget\s*=\s*(["'])(?i:scoreview)\1""")
_DMD_IMAGE_RE = re.compile(rb'<DMDImage\s[^>]*?Value\s*=\s*"[^"]')


@dataclass
class B2SInfo:
    has_dmd_image: bool = False
    has_displays: bool = False
    error: str | None = None


def inspect_b2s(path: str) -> B2SInfo:
    """Checks a .directb2s for a score view (DMD) image and an existing
    <Displays> section, without parsing the (large) file."""
    try:
        with open(path, "rb") as f:
            with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mm:
                head = mm[:4]
                if head[:2] in (b"\xff\xfe", b"\xfe\xff"):
                    return B2SInfo(error="utf16")
                if mm.find(b"<DirectB2SData") < 0:
                    return B2SInfo(error="not_b2s")
                return B2SInfo(has_dmd_image=_DMD_IMAGE_RE.search(mm) is not None,
                               has_displays=_SCORE_VIEW_DMD_RE.search(mm) is not None)
    except ValueError:  # mmap of an empty file
        return B2SInfo(error="not_b2s")
    except OSError as e:
        return B2SInfo(error=f"io:{e.strerror or e}")


###############################################################################
# Scan


class Kind(Enum):
    NO_B2S = "no_b2s"            # no backglass: can't be modified
    B2S_ERROR = "b2s_error"      # unreadable backglass: can't be modified
    NO_DMD_IMAGE = "no_dmd_image"  # backglass without score view image: can't be modified
    HAS_DISPLAYS = "has_displays"  # already has a <Displays> section
    CANDIDATE = "candidate"      # ROM / table found in DmdDevice.ini
    OTHER = "other"              # not found in DmdDevice.ini


@dataclass
class TableEntry:
    name: str                      # table file name without extension
    vpx_path: str
    b2s_path: str | None
    rom: str | None = None
    ini_section: str | None = None
    b2s: B2SInfo = field(default_factory=B2SInfo)

    @property
    def kind(self) -> Kind:
        if self.b2s_path is None:
            return Kind.NO_B2S
        if self.b2s.error:
            return Kind.B2S_ERROR
        if not self.b2s.has_dmd_image:
            return Kind.NO_DMD_IMAGE
        if self.b2s.has_displays:
            return Kind.HAS_DISPLAYS
        if self.ini_section:
            return Kind.CANDIDATE
        return Kind.OTHER

    @property
    def selectable(self) -> bool:
        return self.kind in (Kind.HAS_DISPLAYS, Kind.CANDIDATE, Kind.OTHER)

    @property
    def selected_by_default(self) -> bool:
        return self.kind is Kind.CANDIDATE


def find_tables(tables_dir: str) -> list[tuple[str, str | None]]:
    """Returns (vpx path, directb2s path or None) for every .vpx found in the
    folder and its subfolders. The backglass is the .directb2s with the same
    name in the same folder (case insensitive)."""
    found = []
    for root, dirs, files in os.walk(tables_dir):
        dirs.sort(key=str.lower)
        b2s = {os.path.splitext(f)[0].lower(): f for f in files if f.lower().endswith(".directb2s")}
        for f in sorted(files, key=str.lower):
            stem, ext = os.path.splitext(f)
            if ext.lower() == ".vpx":
                match = b2s.get(stem.lower())
                found.append((os.path.join(root, f), os.path.join(root, match) if match else None))
    return found


def scan_tables(tables: Iterable[tuple[str, str | None]], ini: DmdDeviceIni | None,
                progress: Callable[[int, str], None] | None = None,
                should_stop: Callable[[], bool] | None = None) -> list[TableEntry]:
    entries = []
    for i, (vpx, b2s) in enumerate(tables):
        if should_stop is not None and should_stop():
            break
        name = os.path.splitext(os.path.basename(vpx))[0]
        if progress is not None:
            progress(i, name)
        entry = TableEntry(name=name, vpx_path=vpx, b2s_path=b2s)
        entry.rom = read_vpx_rom(vpx)
        if ini is not None:
            entry.ini_section = ini.find_section(entry.rom, name)
        if b2s is not None:
            entry.b2s = inspect_b2s(b2s)
        entries.append(entry)
    return entries
