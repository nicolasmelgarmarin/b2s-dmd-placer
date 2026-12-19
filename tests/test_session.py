# SPDX-License-Identifier: GPL-3.0-or-later
import json
import os
import tempfile
import unittest

from b2s_dmd_placer.scanner import B2SInfo, TableEntry
from b2s_dmd_placer.session import VERSION, Session


class TestSession(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "sub", "session.json")

    def tearDown(self):
        self.dir.cleanup()

    def test_roundtrip(self):
        entries = [
            TableEntry("AFM", "C:/t/AFM.vpx", "C:/t/AFM.directb2s", rom="afm_113b", ini_section="afm_113b",
                       b2s=B2SInfo(has_dmd_image=True)),
            TableEntry("No B2S", "C:/t/x/No B2S.vpx", None),
            TableEntry("Broken", "C:/t/Broken.vpx", "C:/t/Broken.directb2s", b2s=B2SInfo(error="bad xml")),
        ]
        s = Session(tables_dir="C:/t", with_ini=True, scanned_at="2026-12-19 10:00", entries=entries,
                    checked=[True, False, False], statuses=["Done", None, None], sort_col="rom",
                    sort_desc=True, filter="mars")
        s.save(self.path)
        loaded = Session.load(self.path)
        self.assertEqual(loaded, s)

    def test_missing_or_bad(self):
        self.assertIsNone(Session.load(self.path))
        os.makedirs(os.path.dirname(self.path))
        for content in ("not json", "[]", json.dumps({"version": VERSION + 1, "tables": []}),
                        json.dumps({"version": VERSION, "tables": 5})):
            with open(self.path, "w", encoding="utf-8") as f:
                f.write(content)
            self.assertIsNone(Session.load(self.path), content)

    def test_bad_rows_skipped(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({"version": VERSION, "tables": [{"name": 3}, {"name": "A", "vpx_path": "A.vpx", "rom": 7}]}, f)
        s = Session.load(self.path)
        self.assertEqual([e.name for e in s.entries], ["A"])
        self.assertIsNone(s.entries[0].rom)
        self.assertEqual(s.checked, [False])


if __name__ == "__main__":
    unittest.main()
