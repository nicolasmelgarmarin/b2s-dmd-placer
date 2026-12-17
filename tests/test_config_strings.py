# SPDX-License-Identifier: GPL-3.0-or-later
import json
import os
import string
import sys
import tempfile
import unittest

from b2s_dmd_placer import strings
from b2s_dmd_placer.b2s_file import ManualPosition
from b2s_dmd_placer.config import Settings, path_key
from b2s_dmd_placer.detect import Rect


class TestSettings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "sub", "config.json")

    def test_roundtrip(self):
        s = Settings(ini_path="C:/x/DmdDevice.ini", tables_dir="C:/t", aspect_ratio=3.0, backup=False)
        s.set_manual("C:/t/A/A.directb2s", ManualPosition(Rect(1, 2, 300, 75), 1920, 1080))
        s.save(self.path)
        loaded = Settings.load(self.path)
        self.assertEqual((loaded.ini_path, loaded.tables_dir, loaded.aspect_ratio, loaded.backup),
                         ("C:/x/DmdDevice.ini", "C:/t", 3.0, False))
        self.assertEqual(loaded.get_manual("C:/t/A/A.directb2s"), ManualPosition(Rect(1, 2, 300, 75), 1920, 1080))

    def test_manual_set_get_clear(self):
        s = Settings()
        self.assertIsNone(s.get_manual("x.directb2s"))
        s.set_manual("x.directb2s", ManualPosition(Rect(5, 6, 7, 8), 100, 50))
        self.assertEqual(s.get_manual(os.path.abspath("x.directb2s")).rect, Rect(5, 6, 7, 8))
        if sys.platform == "win32":  # paths are case insensitive there
            self.assertIsNotNone(s.get_manual("X.DIRECTB2S"))
        s.clear_manual("x.directb2s")
        self.assertIsNone(s.get_manual("x.directb2s"))
        s.clear_manual("x.directb2s")  # no error when absent

    def test_bad_values_ignored(self):
        os.makedirs(os.path.dirname(self.path))
        good = {"x": 1, "y": 2, "w": 3, "h": 4, "image_w": 5, "image_h": 6}
        with open(self.path, "w") as f:
            json.dump({"aspect_ratio": 8, "backup": "yes", "tables_dir": 5, "language": "es",
                       "manual_positions": {path_key("good"): good, "bad1": {"x": 1}, "bad2": dict(good, w=0),
                                            "bad3": dict(good, x="1"), "bad4": dict(good, y=True)}}, f)
        s = Settings.load(self.path)
        self.assertEqual(s.aspect_ratio, 8.0)  # int accepted as float
        self.assertTrue(s.backup)              # wrong type: default kept
        self.assertEqual(s.tables_dir, "")
        self.assertEqual(list(s.manual_positions), [path_key("good")])
        for content in ("not json", "[1, 2]"):
            with open(self.path, "w") as f:
                f.write(content)
            self.assertEqual(Settings.load(self.path), Settings())

    def test_theme(self):
        os.makedirs(os.path.dirname(self.path))
        for value, expected in (("dark", "dark"), ("light", "light"), ("purple", "system"), (3, "system")):
            with open(self.path, "w") as f:
                json.dump({"theme": value}, f)
            self.assertEqual(Settings.load(self.path).theme, expected)

    def test_missing(self):
        self.assertEqual(Settings.load(os.path.join(self.tmp.name, "nope", "c.json")), Settings())


class TestStrings(unittest.TestCase):
    def test_all_format(self):
        for key, text in strings.TEXT.items():
            fields = {f for _, f, _, _ in string.Formatter().parse(text) if f}
            strings.t(key, **{f: "1" for f in fields})

    def test_error_text(self):
        self.assertEqual(strings.error_text("not_detected"), "no DMD area detected on the image")
        self.assertIn("boom", strings.error_text("io", "boom"))
        self.assertEqual(strings.error_text("weird_code"), "weird_code")


if __name__ == "__main__":
    unittest.main()
