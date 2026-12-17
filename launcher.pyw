# SPDX-License-Identifier: GPL-3.0-or-later
"""Starts the application without a console window (pythonw), and is the
entry point of the PyInstaller build."""
import multiprocessing
import sys

if __name__ == "__main__":
    multiprocessing.freeze_support()  # worker processes of the frozen build
    if "--selftest" in sys.argv:
        from b2s_dmd_placer.selftest import run

        sys.exit(run())
    from b2s_dmd_placer.app import main

    main()
