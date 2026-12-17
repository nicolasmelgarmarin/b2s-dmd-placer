# SPDX-License-Identifier: GPL-3.0-or-later
import multiprocessing

if __name__ == "__main__":
    # Needed by the worker processes in a frozen (PyInstaller) build
    multiprocessing.freeze_support()
    from b2s_dmd_placer.app import main

    main()
