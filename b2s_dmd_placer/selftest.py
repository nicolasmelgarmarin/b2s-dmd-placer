# SPDX-License-Identifier: GPL-3.0-or-later
"""'--selftest': processes a synthetic backglass through the worker process
pool, as the 'Apply changes' button does, to check a build (in particular a
frozen one, where worker processes restart the executable). Exit code 0 on
success."""

from __future__ import annotations

import base64
import concurrent.futures
import io
import os
import tempfile

import numpy as np
from PIL import Image

from .b2s_file import process_b2s
from .detect import Rect


def _sample() -> bytes:
    img = np.full((540, 960, 3), 200, np.uint8)
    img[200:420, 60:900] = 8
    out = io.BytesIO()
    Image.fromarray(img).save(out, format="PNG")
    b64 = base64.b64encode(out.getvalue()).decode()
    return (f'<DirectB2SData Version="1.2">\r\n  <Images>\r\n    <DMDImage Value="{b64}" />\r\n'
            f'  </Images>\r\n</DirectB2SData>\r\n').encode()


def run() -> int:
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "selftest.directb2s")
        with open(path, "wb") as f:
            f.write(_sample())
        with concurrent.futures.ProcessPoolExecutor(max_workers=2) as pool:
            result = pool.submit(process_b2s, path, 4.0, True).result(timeout=120)
        ok = result.error_code is None and result.rect == Rect(61, 201, 838, 209) and os.path.exists(path + ".bak")
        print("selftest", "OK" if ok else "FAILED", result)
        return 0 if ok else 1
