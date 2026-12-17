# SPDX-License-Identifier: GPL-3.0-or-later
"""Builds a single-file executable with PyInstaller: dist/B2S-DMD-Placer(.exe).

    python -m pip install -r requirements-build.txt
    python build_exe.py
"""
import os
import sys
import unittest

import PyInstaller.__main__

HERE = os.path.dirname(os.path.abspath(__file__))


def main() -> int:
    os.chdir(HERE)
    sys.path.insert(0, HERE)
    tests = unittest.defaultTestLoader.discover("tests", top_level_dir=HERE)
    if not unittest.TextTestRunner(verbosity=1).run(tests).wasSuccessful():
        print("Tests failed: not building.")
        return 1

    # Python 3.13.0 can't find Tcl/Tk from a virtual environment, and PyInstaller
    # then silently leaves tkinter out of the build: point it to the base install
    from b2s_dmd_placer.app import ensure_tcl_tk
    ensure_tcl_tk()

    PyInstaller.__main__.run([
        "--noconfirm", "--clean", "--onefile", "--windowed",
        "--name", "B2S-DMD-Placer",
        "--collect-data", "sv_ttk",  # theme files (.tcl, .png)
        "--add-data", os.pathsep.join(("b2s_dmd_placer/assets", "b2s_dmd_placer/assets")),
        "--icon", "b2s_dmd_placer/assets/icon.ico",
        "launcher.pyw",
    ])
    print("\nBuilt:", os.path.join(HERE, "dist", "B2S-DMD-Placer" + (".exe" if sys.platform == "win32" else "")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
