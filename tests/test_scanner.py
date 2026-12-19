# SPDX-License-Identifier: GPL-3.0-or-later
import os
import struct
import tempfile
import unittest

from b2s_dmd_placer import scanner
from b2s_dmd_placer.scanner import (DmdDeviceIni, Kind, TableEntry, B2SInfo, find_tables, inspect_b2s,
                                    read_vpx_rom, rom_from_script, scan_tables, strip_vbs_comment)

from .helpers import directb2s, png_bytes


class TestRomFromScript(unittest.TestCase):
    def test_commented_alternative_ignored(self):
        script = 'Option Explicit\r\nConst cGameName = "acd_170h"\r\n\'Const cGameName = "acd_170hc" \'Color Rom\r\n'
        self.assertEqual(rom_from_script(script), "acd_170h")

    def test_commented_first(self):
        script = '\'Const cGameName = "cv_20hc"\nConst cGameName = "cv_20h"\n'
        self.assertEqual(rom_from_script(script), "cv_20h")

    def test_inline_comment_and_rem(self):
        script = 'REM Const cGameName = "nope"\nDim x : x = 1 \' cGameName = "nope2"\n   Const cGameName="afm_113b" \' AFM\n'
        self.assertEqual(rom_from_script(script), "afm_113b")

    def test_apostrophe_inside_string(self):
        self.assertEqual(strip_vbs_comment('x = "it\'s" \' comment'), 'x = "it\'s" ')
        self.assertEqual(rom_from_script('Const cGameName = "rock\'n" \' c'), "rock'n")

    def test_controller_fallback(self):
        script = 'Sub Table1_Init\n  Controller.GameName = "tz_94ch"\nEnd Sub\n'
        self.assertEqual(rom_from_script(script), "tz_94ch")

    def test_cgamename_preferred_over_controller(self):
        script = 'Controller.GameName = "other"\nConst cGameName = "main"\n'
        self.assertEqual(rom_from_script(script), "main")

    def test_none(self):
        self.assertIsNone(rom_from_script("Sub Table1_Init\nEnd Sub\n"))
        self.assertIsNone(rom_from_script('Const cGameName = ""\n'))


class TestVpxScript(unittest.TestCase):
    def test_code_record(self):
        script = b'Const cGameName = "mm_109c"\r\n'
        data = b"\x04\x00\x00\x00NAME\x00\x00\x00\x00" + b"\x04\x00\x00\x00CODE" + struct.pack("<i", len(script)) + script + b"\x04\x00\x00\x00ENDB"
        self.assertEqual(scanner._script_from_game_data(data), script.decode())

    def test_code_record_truncated(self):
        data = b"\x04\x00\x00\x00CODE" + struct.pack("<i", 1000) + b"short"
        self.assertIsNone(scanner._script_from_game_data(data))

    def test_raw_fallback_for_non_ole_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "t.vpx")
            with open(path, "wb") as f:
                f.write(b"\x00junk\r\n'Const cGameName = \"alt\"\r\nConst cGameName = \"real_rom\" ' c\r\n\x00")
            self.assertEqual(read_vpx_rom(path), "real_rom")

    def test_empty_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "t.vpx")
            open(path, "wb").close()
            self.assertIsNone(read_vpx_rom(path))

    @unittest.skipUnless(os.environ.get("VPX_SAMPLE"), "set VPX_SAMPLE=<.vpx> and VPX_ROM=<rom>")
    def test_real_table(self):
        self.assertEqual(read_vpx_rom(os.environ["VPX_SAMPLE"]), os.environ.get("VPX_ROM"))


INI = """
[global]
plugin.0.path = x

[virtualdmd]
enabled = true
left = 2017

[mt_145h]
virtualdmd left = 1994
virtualdmd top = 624
virtualdmd width = 1130
virtualdmd height = 371

[jupk_600]
virtualdmd style = default

; [commented]
[AFM_113B]
Virtualdmd Left = 2027

[JAWS (Original 2013)]
virtualdmd left = 1970

[gw]
virtualdmd left = 1
"""


class TestDmdDeviceIni(unittest.TestCase):
    def setUp(self):
        self.ini = DmdDeviceIni.parse(INI)

    def test_position_required(self):
        self.assertTrue(self.ini.has_position("mt_145h"))
        self.assertFalse(self.ini.has_position("jupk_600"))  # style only
        self.assertFalse(self.ini.has_position("virtualdmd"))  # global section
        self.assertFalse(self.ini.has_position("missing"))

    def test_case_insensitive(self):
        self.assertEqual(self.ini.find_section("afm_113b", "Attack from Mars"), "AFM_113B")

    def test_by_rom(self):
        self.assertEqual(self.ini.find_section("mt_145h", "Monster Bash"), "mt_145h")
        self.assertIsNone(self.ini.find_section("jupk_600", "Jurassic Park"))
        self.assertIsNone(self.ini.find_section(None, "Unknown"))

    def test_by_table_name(self):
        self.assertEqual(self.ini.find_section(None, "JAWS (Original 2013) v1.2"), "JAWS (Original 2013)")
        self.assertEqual(self.ini.find_section("jaws", "JAWS (Original 2013)"), "JAWS (Original 2013)")
        # Short ROM-like section names never match as a prefix
        self.assertIsNone(self.ini.find_section(None, "gw_l5 table"))

    def test_load_file_with_bom(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "DmdDevice.ini")
            with open(path, "wb") as f:
                f.write("\ufeff[ij_l7]\r\nvirtualdmd top = 3\r\n".encode("utf-8"))
            self.assertTrue(DmdDeviceIni.load(path).has_position("ij_l7"))


class TestInspectB2S(unittest.TestCase):
    def write(self, d, data, name="x.directb2s"):
        path = os.path.join(d, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def test_cases(self):
        png = png_bytes(64, 32)
        with tempfile.TemporaryDirectory() as d:
            info = inspect_b2s(self.write(d, directb2s(png)))
            self.assertEqual((info.has_dmd_image, info.has_displays, info.error), (True, False, None))
            info = inspect_b2s(self.write(d, directb2s(None)))
            self.assertEqual((info.has_dmd_image, info.has_displays), (False, False))
            info = inspect_b2s(self.write(d, directb2s(png, displays='  <Displays>\r\n    <DMD Target="ScoreView" X="1" Y="1" W="1" H="1"/>\r\n  </Displays>')))
            self.assertEqual((info.has_dmd_image, info.has_displays), (True, True))
            info = inspect_b2s(self.write(d, directb2s(png, displays="  <Displays/>")))
            self.assertFalse(info.has_displays)  # no score view DMD in it
            info = inspect_b2s(self.write(d, directb2s(png, displays='  <Displays>\r\n    <DMD Target="Backglass" X="1" Y="1" W="1" H="1"/>\r\n  </Displays>')))
            self.assertFalse(info.has_displays)  # a backglass DMD only
            info = inspect_b2s(self.write(d, directb2s(png, displays="  <Displays>\r\n    <DMD X='1' Target = 'scoreview' />\r\n  </Displays>")))
            self.assertTrue(info.has_displays)
            info = inspect_b2s(self.write(d, directb2s(png, displays="  <Displays>\r\n    <DMD target='ScoreView'/>\r\n  </Displays>")))
            self.assertFalse(info.has_displays)  # 'target' is not the plugin's attribute
            info = inspect_b2s(self.write(d, b'<DirectB2SData>\n<Images><DMDImage Value="" /></Images>\n</DirectB2SData>'))
            self.assertFalse(info.has_dmd_image)
            self.assertEqual(inspect_b2s(self.write(d, b"")).error, "not_b2s")
            self.assertEqual(inspect_b2s(self.write(d, b"<html></html>")).error, "not_b2s")
            self.assertEqual(inspect_b2s(self.write(d, "<DirectB2SData/>".encode("utf-16"))).error, "utf16")
            self.assertTrue(inspect_b2s(os.path.join(d, "missing.directb2s")).error.startswith("io:"))


class TestFindAndScan(unittest.TestCase):
    def test_pairs_and_kinds(self):
        png = png_bytes(64, 32)
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "sub"))
            os.makedirs(os.path.join(d, "Zeta (Bally 1992)", "deeper"))
            files = {
                "Alpha (Williams 1990).vpx": b'Const cGameName = "alpha_l1"\n',
                "alpha (williams 1990).DIRECTB2S": directb2s(png),  # case insensitive pairing
                "Beta.vpx": b'Const cGameName = "beta"\n',          # no backglass
                "Gamma.vpx": b'Const cGameName = "gamma"\n',
                "Gamma.directb2s": directb2s(None),                 # no DMD image
                "Delta.vpx": b'Const cGameName = "delta"\n',
                "Delta.directb2s": directb2s(png, displays='  <Displays>\r\n    <DMD Target="ScoreView" X="1" Y="1" W="1" H="1"/>\r\n  </Displays>'),
                "sub/Epsilon.vpx": b'Sub Init\nEnd Sub\n',          # no ROM, in a subfolder
                "sub/Epsilon.directb2s": directb2s(png),
                "Orphan.directb2s": directb2s(png),                  # backglass without table: ignored
                # VPX 10.9 layout: one folder per table, any depth
                "Zeta (Bally 1992)/Zeta (Bally 1992).vpx": b'Const cGameName = "zeta"\n',
                "Zeta (Bally 1992)/Zeta (Bally 1992).directb2s": directb2s(png),
                "Zeta (Bally 1992)/deeper/Eta.vpx": b'Const cGameName = "eta"\n',
            }
            for name, content in files.items():
                with open(os.path.join(d, name), "wb") as f:
                    f.write(content)
            tables = find_tables(d)
            self.assertEqual([os.path.basename(v) for v, _ in tables],
                             ["Alpha (Williams 1990).vpx", "Beta.vpx", "Delta.vpx", "Gamma.vpx", "Epsilon.vpx",
                              "Zeta (Bally 1992).vpx", "Eta.vpx"])
            pairs = {os.path.relpath(v, d): b and os.path.relpath(b, d) for v, b in tables}
            self.assertEqual(pairs[os.path.join("Zeta (Bally 1992)", "Zeta (Bally 1992).vpx")],
                             os.path.join("Zeta (Bally 1992)", "Zeta (Bally 1992).directb2s"))
            self.assertIsNone(pairs[os.path.join("Zeta (Bally 1992)", "deeper", "Eta.vpx")])
            self.assertIsNone(dict((os.path.basename(v), b) for v, b in tables)["Beta.vpx"])

            ini = DmdDeviceIni.parse("[alpha_l1]\nvirtualdmd left=1\n[delta]\nvirtualdmd left=1\n")
            seen = []
            entries = {e.name: e for e in scan_tables(tables, ini, progress=lambda i, n: seen.append(i))}
            self.assertEqual(seen, list(range(7)))
            self.assertEqual(entries["Alpha (Williams 1990)"].kind, Kind.CANDIDATE)
            self.assertEqual(entries["Zeta (Bally 1992)"].kind, Kind.OTHER)
            self.assertEqual(entries["Eta"].kind, Kind.NO_B2S)
            self.assertTrue(entries["Alpha (Williams 1990)"].selected_by_default)
            self.assertEqual(entries["Beta"].kind, Kind.NO_B2S)
            self.assertEqual(entries["Gamma"].kind, Kind.NO_DMD_IMAGE)
            self.assertEqual(entries["Delta"].kind, Kind.HAS_DISPLAYS)
            self.assertFalse(entries["Delta"].selected_by_default)  # red, unchecked even if in the ini
            self.assertEqual(entries["Delta"].ini_section, "delta")
            self.assertEqual(entries["Epsilon"].kind, Kind.OTHER)
            self.assertIsNone(entries["Epsilon"].rom)
            self.assertFalse(entries["Beta"].selectable)
            self.assertFalse(entries["Gamma"].selectable)
            self.assertTrue(entries["Epsilon"].selectable)

    def test_without_ini_nothing_checked(self):
        png = png_bytes(64, 32)
        with tempfile.TemporaryDirectory() as d:
            for name, content in {"A.vpx": b'Const cGameName = "a"\n', "A.directb2s": directb2s(png)}.items():
                with open(os.path.join(d, name), "wb") as f:
                    f.write(content)
            (entry,) = scan_tables(find_tables(d), None)
            self.assertEqual(entry.kind, Kind.OTHER)
            self.assertFalse(entry.selected_by_default)
            self.assertTrue(entry.selectable)

    def test_stop(self):
        self.assertEqual(scan_tables([("a.vpx", None)], None, should_stop=lambda: True), [])

    def test_unreadable_b2s_not_selectable(self):
        e = TableEntry(name="x", vpx_path="x.vpx", b2s_path="x.directb2s", b2s=B2SInfo(error="not_b2s"))
        self.assertEqual(e.kind, Kind.B2S_ERROR)
        self.assertFalse(e.selectable)


if __name__ == "__main__":
    unittest.main()
