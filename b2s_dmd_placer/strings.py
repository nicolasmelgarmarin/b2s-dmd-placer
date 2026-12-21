# SPDX-License-Identifier: GPL-3.0-or-later
"""User interface texts."""

from __future__ import annotations

TEXT: dict[str, str] = {
    "app_title": "B2S DMD Placer — score view DMD window for VPX 10.9",
    "app_name": "B2S DMD Placer",
    "app_tagline": "Score view DMD window for VPX 10.9 backglasses  ·  v{version}",
    "theme_system": "Theme: system",
    "theme_light": "Theme: light",
    "theme_dark": "Theme: dark",
    "theme_blue": "Theme: blue",
    "settings": "Settings",
    "ini_path": "DmdDevice.ini file",
    "ini_path_hint": "Optional · its tables are checked",
    "tables_dir": "Tables folder",
    "tables_dir_hint": "Subfolders included",
    "browse": "Browse…",
    "clear": "Clear",
    "aspect": "DMD aspect ratio",
    "aspect_4": "4:1 (128×32, the usual one)",
    "aspect_3": "3:1 (192×64)",
    "aspect_8": "8:1 (128×16)",
    "backup": "Keep a backup (.directb2s.bak)",
    "scan": "Scan tables",
    "find": "Find DMD positions",
    "apply": "Apply changes",
    "cancel": "Cancel",
    "view_position": "View / edit position…",
    "select_all": "Check all",
    "select_none": "Uncheck all",
    "select_candidates": "Check DmdDevice.ini ones",
    "col_check": "✓",
    "col_table": "Table",
    "col_path": "Folder",
    "col_rom": "ROM",
    "col_status": "Status",
    "legend_checked": "Will be modified",
    "legend_normal": "Not checked",
    "legend_displays": "Already has a score view DMD, or the DMD found is too small",
    "legend_disabled": "Can't be modified (no directb2s / no score view image)",
    "hint": "Click the ✓ column or press Space to check / uncheck  ·  Right click a table for more",
    "stat_total": "tables",
    "stat_checked": "checked",
    "stat_manual": "manual positions",
    "filter": "Filter",
    "filter_hint": "Table name or ROM  ·  Ctrl+F  ·  On the list, type a letter to jump to a table",
    "filter_count": "{shown} of {total} tables shown",
    "empty_filter": "No table matches the filter.",
    "empty_list": "No tables yet.\nChoose the tables folder and press 'Scan tables'.",
    "ready": "Ready.",
    "scanning": "Scanning {i}/{n}: {name}",
    "scan_done": "Scan finished: {n} tables.",
    "scan_done_no_ini": "Scan finished: {n} tables (no DmdDevice.ini: none checked automatically).",
    "session_loaded": "Last list loaded: {n} tables (scanned {date}). Scan again to refresh it.",
    "rescan_title": "Scan the tables again",
    "rescan_confirm": "Scanning starts from scratch, as on the first run: the list, check marks, statuses, "
                      "found positions and manual positions saved so far will be deleted.\n\n"
                      "The folders and options are kept, and changes already applied to the directb2s "
                      "files are not undone.\n\nScan again?",
    "scan_cancelled": "Scan cancelled.",
    "listing": "Looking for tables…",
    "applying": "Modifying {i}/{n}: {name}",
    "finding": "Finding the DMD position {i}/{n}: {name}",
    "find_done": "Positions found: {ok}, not found: {failed}.",
    "find_cancelled": "Cancelled: {ok} positions found, {failed} not found.",
    "find_title": "Find DMD positions",
    "find_confirm": "The DMD position of {n} checked tables will be found automatically, "
                    "from the score view image of their directb2s.\n{displays}{skipped}{hidden}\n"
                    "Nothing is written to the directb2s files until 'Apply changes'.\n\nContinue?",
    "find_displays": "\n{n} of them already have a score view DMD in their directb2s: "
                     "their position will be found again (the existing one is not used).\n",
    "find_skipped": "\n{n} checked tables already have a position (found or manual) and are skipped.\n",
    "find_nothing": "All the checked tables ({n}) already have a position (found or manual).",
    "find_errors_hint": "Set their position by hand with 'View / edit position…'.",
    "find_narrow_hint": "{n} of them, where the area found is too small, have been unchecked (shown in red).",
    "missing_title": "Tables without a DMD position",
    "missing_positions": "{n} checked tables have no DMD position yet:\n\n{names}\n\n"
                         "Press 'Find DMD positions' first. Where the position can't be found, "
                         "set it by hand with 'View / edit position…', or uncheck the table.\n\n"
                         "Nothing has been changed.",
    "apply_done": "Finished: {ok} modified, {failed} failed.",
    "apply_cancelled": "Cancelled: {ok} modified, {failed} failed.",
    "status_no_b2s": "No directb2s file",
    "status_no_dmd_image": "The directb2s has no score view (DMD) image",
    "status_b2s_error": "Can't read the directb2s ({error})",
    "status_has_displays": "Already has a score view DMD",
    "status_candidate": "In DmdDevice.ini [{section}]",
    "status_other": "ROM not found in DmdDevice.ini",
    "status_other_no_ini": "No DmdDevice.ini",
    "status_no_rom": "The table sets no ROM",
    "status_manual": "Manual position X={x} Y={y} W={w} H={h}",
    "status_found": "Position found X={x} Y={y} W={w} H={h}",
    "status_no_position": "Position not found yet",
    "status_find_failed": "Position not found: {error}",
    "status_done": "Modified: X={x} Y={y} W={w} H={h}",
    "status_done_manual": "Modified (manual position): X={x} Y={y} W={w} H={h}",
    "status_failed": "Error: {error}",
    "status_queued": "Pending…",
    "err_utf16": "UTF-16 encoding not supported",
    "err_not_b2s": "not a directb2s file",
    "err_no_dmd_image": "no score view image",
    "err_bad_image": "the score view image can't be read",
    "err_not_detected": "no DMD area detected on the image",
    "err_too_narrow": "the area found is narrower than half the image, probably not the DMD",
    "err_invalid_source": "the directb2s is not valid XML",
    "err_invalid_result": "invalid result; nothing saved",
    "err_manual_mismatch": "the saved position doesn't fit the score view image any more; find or set it again",
    "err_io": "read/write error",
    "err_unexpected": "unexpected error",
    "err_title": "Error",
    "err_no_tables_dir": "Choose an existing tables folder.",
    "err_ini_missing": "The DmdDevice.ini file can't be found:\n{path}\n\nScan without it? (no table will be checked automatically)",
    "err_ini_read": "Can't read DmdDevice.ini: {error}",
    "err_none_checked": "No table is checked.",
    "err_select_table": "Select a table with a directb2s that has a score view image.",
    "confirm_title": "Confirm changes",
    "confirm_apply": "A <Displays> section will be added to {n} directb2s files{replace}.\n{manual}\n{backup}\n\nApply the changes?",
    "confirm_replace": " (the existing score view DMD of {n} will be replaced)",
    "confirm_manual": "{n} of them use a manual position.\n",
    "confirm_hidden": "{n} of them are hidden by the filter.\n",
    "confirm_backup_on": "A copy of each original file is kept as .directb2s.bak (an existing one is kept as is).",
    "confirm_backup_off": "WARNING: no backup will be kept.",
    "result_title": "Result",
    "result_errors": "Tables with errors:",
    "result_more": "… and {n} more",
    "busy": "Wait for the current operation to finish.",
    "quit_busy": "An operation is running. Cancel it and quit?",
    "menu_view": "View / edit position…",
    "menu_open_folder": "Open folder",
    "menu_forget_found": "Forget found position",
    # Position editor
    "editor_title": "DMD position — {name}",
    "editor_heading": "DMD position",
    "editor_loading": "Reading the score view image…",
    "editor_calculating": "Calculating the automatic position…",
    "editor_calculated": "Automatic position calculated: Save to accept it (and check the table), "
                         "or adjust it first.",
    "editor_not_calculated": "This table has no position yet: press Calculate automatic position, "
                             "or Next table to skip it.",
    "editor_help": "Drag the red rectangle to move it, drag its handles to resize it; arrow keys move it by "
                   "1 pixel (Shift: 10). Each table shows the position it already has (manual, found by 'Find DMD "
                   "positions', or already in the directb2s); nothing is calculated until you press Calculate "
                   "automatic position. Save (Ctrl+S) checks the table: a position moved by hand is kept as manual, "
                   "an automatic one untouched stays automatic. Remove DMD is for backglasses that shouldn't have "
                   "one: Save then unchecks the table. Previous / Next (Page Up / Page Down) go through the tables "
                   "of the list, in its order and filter. Esc closes.",
    "editor_keep_ratio": "Keep the DMD aspect ratio",
    "editor_save": "Save",
    "editor_calc": "Calculate automatic position",
    "editor_close": "Close",
    "editor_prev": "◀  Previous table",
    "editor_next": "Next table  ▶",
    "editor_counter": "Table {i} of {n}",
    "editor_counter_out": "Not in the list now ({n} tables)",
    "editor_checked": "Checked",
    "editor_unchecked": "Not checked",
    "editor_saved_manual": "Saved as a manual position: the table is checked.",
    "editor_saved_auto": "Automatic position accepted: the table is checked.",
    "editor_removed_saved": "DMD removed: the table forgot its positions and is unchecked.",
    "editor_state_removed_saved": "DMD removed",
    "editor_unsaved_nav": "The position of this table has unsaved changes.\n\nSave them before moving on?\n\n"
                          "Yes: save and continue  ·  No: discard them and continue  ·  Cancel: stay",
    "editor_remove": "Remove DMD",
    "editor_removed": "DMD removed. Save to forget this table's positions and uncheck it "
                      "(Calculate automatic position brings a rectangle back).",
    "editor_state_removed": "DMD removed, not saved",
    "editor_state_calculated": "Calculated, not saved",
    "editor_state_calculating": "Calculating…",
    "editor_state_none": "No position yet",
    "editor_state_found": "Automatic position (found)",
    "editor_state_file": "Already in the directb2s",
    "editor_state_manual": "Manual position: used instead of the automatic one",
    "editor_state_modified": "Modified, not saved",
    "editor_image": "Image {w}×{h}",
    "editor_unsaved_title": "Unsaved changes",
    "editor_unsaved": "The position has unsaved changes.\n\nClose without saving them?",
    "editor_calc_confirm": "Forget the manual position of this table and calculate the automatic one?",
    "editor_no_detection": "Automatic detection found no DMD area: place the rectangle by hand.",
    "editor_too_narrow": "Automatic detection only found an area narrower than half the image ({w} px of {iw} px), "
                         "probably not the DMD: place the rectangle by hand.",
    "editor_mismatch": "The saved manual position was set on a {mw}×{mh} image, but the image is now {w}×{h}: "
                       "it can't be used. Press Calculate automatic position, adjust it and save it.",
    "filetype_ini": "INI files",
    "filetype_all": "All files",
}


def t(key: str, **kwargs) -> str:
    text = TEXT[key]
    return text.format(**kwargs) if kwargs else text


def error_text(code: str | None, detail: str = "") -> str:
    key = f"err_{code}"
    text = TEXT.get(key, code or "")
    return f"{text} ({detail})" if detail and code in ("io", "unexpected", "bad_image", "invalid_source", "too_narrow") else text
