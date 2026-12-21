# SPDX-License-Identifier: GPL-3.0-or-later
import os
import tempfile
import unittest
import xml.etree.ElementTree as ET

from b2s_dmd_placer.b2s_file import (B2SError, ManualPosition, check_found_width, apply_displays, backup_path, detect_dmd_rect,
                                     detect_on_image, existing_score_view_rect, extract_dmd_image, is_score_view_dmd,
                                     load_dmd_image, load_score_view,
                                     find_position, process_b2s, validate)
from b2s_dmd_placer.detect import Rect

from .helpers import directb2s, png_bytes

RECT = Rect(160, 572, 1600, 400)
DMD_LINE = b'<DMD Target="ScoreView" X="160" Y="572" W="1600" H="400" GlassRoughness="0.1"/>'


def dmds(data: bytes):
    return ET.fromstring(data).findall("Displays/DMD")


class TestApplyDisplays(unittest.TestCase):
    def test_insert_crlf_two_spaces(self):
        src = directb2s(png_bytes(8, 8))
        out = apply_displays(src, RECT)
        expected_tail = b"  </Images>\r\n  <Displays>\r\n    " + DMD_LINE + b"\r\n  </Displays>\r\n</DirectB2SData>\r\n"
        self.assertTrue(out.endswith(expected_tail), out[-300:])
        # Everything before the insertion point is untouched
        self.assertEqual(out[:len(src) - len(b"</DirectB2SData>\r\n")], src[:len(src) - len(b"</DirectB2SData>\r\n")])
        validate(out, RECT)

    def test_insert_lf_four_spaces(self):
        out = apply_displays(directb2s(png_bytes(8, 8), nl="\n", indent="    "), RECT)
        self.assertIn(b"    <Displays>\n        " + DMD_LINE + b"\n    </Displays>\n</DirectB2SData>", out)
        self.assertNotIn(b"\r", out)

    def test_same_layout_as_plugin_attributes(self):
        (dmd,) = dmds(apply_displays(directb2s(png_bytes(8, 8)), RECT))
        self.assertEqual(dict(dmd.attrib), {"Target": "ScoreView", "X": "160", "Y": "572", "W": "1600", "H": "400",
                                            "GlassRoughness": "0.1"})

    def test_replace_existing_dmd(self):
        old = ('  <Displays>\r\n    <DMD Target="Backglass" X="1" Y="2" W="3" H="4"/>\r\n'
               '    <DMD Target="ScoreView" X="5" Y="6" W="7" H="8">\r\n      <GlassImage Value="QUJD"/>\r\n    </DMD>\r\n'
               '  </Displays>')
        out = apply_displays(directb2s(png_bytes(8, 8), displays=old), RECT)
        backglass, score_view = dmds(out)
        # The backglass display is kept as it was, the score view one is replaced
        self.assertEqual(dict(backglass.attrib), {"Target": "Backglass", "X": "1", "Y": "2", "W": "3", "H": "4"})
        self.assertEqual((score_view.get("Target"), score_view.get("X")), ("ScoreView", "160"))
        self.assertEqual(out.count(b"<Displays>"), 1)
        self.assertNotIn(b"GlassImage", out)
        self.assertIn(b'<DMD Target="Backglass" X="1" Y="2" W="3" H="4"/>', out)  # byte for byte

    def test_backglass_dmds_kept(self):
        # Without Target, or with another one, the plugin shows a DMD on the backglass: kept
        old = ('  <Displays>\r\n    <DMD X="1" Y="2" W="3" H="4"/>\r\n    <DMD Target=\'backglass\' X="5" Y="6" W="7" H="8"/>\r\n'
               '    <DMD Target="SCOREVIEW" X="9" Y="9" W="9" H="9"/>\r\n    <DMD Target="ScoreView" X="8" Y="8" W="8" H="8"/>\r\n'
               '  </Displays>')
        out = apply_displays(directb2s(png_bytes(8, 8), displays=old), RECT)
        self.assertEqual([(d.get("Target"), d.get("X")) for d in dmds(out)],
                         [(None, "1"), ("backglass", "5"), ("ScoreView", "160")])
        self.assertEqual(apply_displays(out, RECT), out)  # idempotent

    def test_is_score_view_dmd(self):
        self.assertTrue(is_score_view_dmd(b'<DMD Target="ScoreView" X="1"/>'))
        self.assertTrue(is_score_view_dmd(b"<DMD X='1' Target = 'scoreview'>"))
        self.assertFalse(is_score_view_dmd(b'<DMD Target="Backglass"/>'))
        self.assertFalse(is_score_view_dmd(b'<DMD X="1"/>'))
        self.assertFalse(is_score_view_dmd(b'<DMD X="1"><Glass Target="ScoreView"/></DMD>'))

    def test_existing_score_view_rect(self):
        old = ('  <Displays>\r\n    <DMD X="1" Y="2" W="3" H="4"/>\r\n'
               '    <DMD GlassRoughness="0.1" Target="scoreview" H="40" W = "160" Y=\'30\' X="20"/>\r\n'
               '    <DMD Target="ScoreView" X="8" Y="8" W="8" H="8"/>\r\n  </Displays>')
        self.assertEqual(existing_score_view_rect(directb2s(png_bytes(8, 8), displays=old)), Rect(20, 30, 160, 40))
        for displays in (None, "  <Displays />", '  <Displays><DMD X="1" Y="2" W="3" H="4"/></Displays>',
                         '  <Displays><DMD Target="ScoreView" X="1" Y="2" W="0" H="4"/></Displays>',
                         '  <Displays><DMD Target="ScoreView" X="1" Y="2" W="3"/></Displays>'):
            with self.subTest(displays=displays):
                self.assertIsNone(existing_score_view_rect(directb2s(png_bytes(8, 8), displays=displays)))
        # The position written by apply_displays is read back
        out = apply_displays(directb2s(png_bytes(8, 8)), RECT)
        self.assertEqual(existing_score_view_rect(out), RECT)

    def test_replace_keeps_other_children(self):
        old = '  <Displays>\r\n    <Other A="1"/>\r\n    <DMD Target="ScoreView" X="5" Y="6" W="7" H="8"/>\r\n  </Displays>'
        out = apply_displays(directb2s(png_bytes(8, 8), displays=old), RECT)
        root = ET.fromstring(out)
        self.assertEqual([c.tag for c in root.find("Displays")], ["Other", "DMD"])

    def test_self_closing_displays(self):
        out = apply_displays(directb2s(png_bytes(8, 8), displays="  <Displays />"), RECT)
        self.assertEqual(len(dmds(out)), 1)
        self.assertEqual(out.count(b"Displays"), 2)

    def test_idempotent(self):
        once = apply_displays(directb2s(png_bytes(8, 8)), RECT)
        twice = apply_displays(once, RECT)
        self.assertEqual(once, twice)

    def test_dmdimage_and_dmdtype_untouched_when_replacing(self):
        src = directb2s(png_bytes(8, 8), displays='  <Displays>\r\n    <DMD Target="ScoreView" X="5" Y="6" W="7" H="8"/>\r\n  </Displays>')
        out = apply_displays(src, RECT)
        self.assertIn(b"<DMDType Value=\"0\" />", out)
        self.assertIn(b"<DMDImage Value=", out)

    def test_closing_root_inline(self):
        out = apply_displays(b'<DirectB2SData><Images><DMDImage Value="x"/></Images></DirectB2SData>', RECT)
        validate(out, RECT)

    def test_rejects_non_b2s(self):
        with self.assertRaises(B2SError) as ctx:
            apply_displays(b"<html></html>", RECT)
        self.assertEqual(ctx.exception.code, "not_b2s")
        with self.assertRaises(B2SError) as ctx:
            apply_displays("<DirectB2SData></DirectB2SData>".encode("utf-16"), RECT)
        self.assertEqual(ctx.exception.code, "utf16")


class TestImageAndDetection(unittest.TestCase):
    def test_extract(self):
        image = extract_dmd_image(directb2s(png_bytes(40, 20)))
        self.assertEqual(image.size, (40, 20))

    def test_extract_missing(self):
        with self.assertRaises(B2SError) as ctx:
            extract_dmd_image(directb2s(None))
        self.assertEqual(ctx.exception.code, "no_dmd_image")

    def test_extract_corrupt(self):
        with self.assertRaises(B2SError) as ctx:
            extract_dmd_image(b'<DirectB2SData><Images><DMDImage Value="bm90IGFuIGltYWdl"/></Images></DirectB2SData>')
        self.assertEqual(ctx.exception.code, "bad_image")

    def test_detect_rgba_and_palette(self):
        # A 1920x1080 score view with a centered 1700x450 dark window
        for mode in ("RGB", "RGBA", "P"):
            with self.subTest(mode=mode):
                data = directb2s(png_bytes(1920, 1080, [(110, 400, 1700, 450)], mode=mode))
                rect = detect_dmd_rect(data)
                # Padding 2, then fitted to 4:1 inside the 1696x446 padded box
                self.assertEqual(rect, Rect(112, 402, 1696, 424))

    def test_not_detected(self):
        with self.assertRaises(B2SError) as ctx:
            # Pure white: never darker than the highest threshold (254). Note that a
            # uniform mid-grey image *is* detected as a whole, as in the plugin
            detect_dmd_rect(directb2s(png_bytes(200, 100, background=(255, 255, 255))))
        self.assertEqual(ctx.exception.code, "not_detected")


class TestProcess(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, data: bytes) -> str:
        path = os.path.join(self.tmp.name, "Table.directb2s")
        with open(path, "wb") as f:
            f.write(data)
        return path

    def read(self, path: str) -> bytes:
        with open(path, "rb") as f:
            return f.read()

    def test_process_with_backup(self):
        original = directb2s(png_bytes(960, 540, [(60, 200, 840, 220)]))
        path = self.write(original)
        result = process_b2s(path)
        self.assertIsNone(result.error_code, result.error_detail)
        self.assertEqual(self.read(backup_path(path)), original)
        (dmd,) = dmds(self.read(path))
        self.assertEqual((int(dmd.get("X")), int(dmd.get("Y")), int(dmd.get("W")), int(dmd.get("H"))),
                         (result.rect.x, result.rect.y, result.rect.w, result.rect.h))
        self.assertFalse(os.path.exists(path + ".tmp"))

        # A second run replaces the section and keeps the first backup (the original file)
        result2 = process_b2s(path)
        self.assertIsNone(result2.error_code)
        self.assertEqual(self.read(backup_path(path)), original)
        self.assertEqual(len(dmds(self.read(path))), 1)

    def test_process_without_backup(self):
        path = self.write(directb2s(png_bytes(960, 540, [(60, 200, 840, 220)])))
        self.assertIsNone(process_b2s(path, backup=False).error_code)
        self.assertFalse(os.path.exists(backup_path(path)))

    def test_failure_leaves_file_untouched(self):
        original = directb2s(png_bytes(300, 200, background=(255, 255, 255)))  # nothing dark
        path = self.write(original)
        result = process_b2s(path)
        self.assertEqual(result.error_code, "not_detected")
        self.assertEqual(self.read(path), original)
        self.assertFalse(os.path.exists(backup_path(path)))

    def test_malformed_source(self):
        bad = directb2s(png_bytes(960, 540, [(60, 200, 840, 220)])).replace(b'<Name Value="TEST" />', b"<Name Value=TEST>")
        path = self.write(bad)
        result = process_b2s(path)
        self.assertEqual(result.error_code, "invalid_source")
        self.assertEqual(self.read(path), bad)

    def test_missing_file(self):
        self.assertEqual(process_b2s(os.path.join(self.tmp.name, "nope.directb2s")).error_code, "io")

    def test_load_and_detect_write_nothing(self):
        original = directb2s(png_bytes(960, 540, [(60, 200, 840, 220)]))
        path = self.write(original)
        image = load_dmd_image(path)
        self.assertEqual(image.size, (960, 540))
        self.assertFalse(detect_on_image(image).empty)
        self.assertEqual(self.read(path), original)

    def test_manual_position_used_instead_of_detection(self):
        path = self.write(directb2s(png_bytes(960, 540, [(60, 200, 840, 220)])))
        manual = ManualPosition(Rect(10, 20, 300, 75), 960, 540)
        result = process_b2s(path, manual=manual)
        self.assertIsNone(result.error_code, result.error_detail)
        self.assertEqual(result.rect, manual.rect)
        (dmd,) = dmds(self.read(path))
        self.assertEqual((dmd.get("X"), dmd.get("Y"), dmd.get("W"), dmd.get("H")), ("10", "20", "300", "75"))

    def test_manual_position_on_image_without_dark_area(self):
        # The manual position works even where the detection finds nothing
        path = self.write(directb2s(png_bytes(300, 200, background=(255, 255, 255))))
        result = process_b2s(path, manual=ManualPosition(Rect(0, 0, 300, 75), 300, 200))
        self.assertIsNone(result.error_code, result.error_detail)

    def test_manual_position_for_another_image_size_refused(self):
        original = directb2s(png_bytes(960, 540, [(60, 200, 840, 220)]))
        path = self.write(original)
        for manual in (ManualPosition(Rect(10, 20, 300, 75), 1920, 1080),   # image changed since
                       ManualPosition(Rect(900, 20, 300, 75), 960, 540)):   # outside the image
            with self.subTest(manual=manual):
                self.assertEqual(process_b2s(path, manual=manual).error_code, "manual_mismatch")
                self.assertEqual(self.read(path), original)

    def test_load_score_view(self):
        data = apply_displays(directb2s(png_bytes(960, 540)), Rect(10, 20, 300, 75))
        path = self.write(data)
        image, existing = load_score_view(path)
        self.assertEqual((image.size, existing), ((960, 540), Rect(10, 20, 300, 75)))
        # Outside the image: not used
        self.write(apply_displays(directb2s(png_bytes(960, 540)), Rect(900, 20, 300, 75)))
        self.assertIsNone(load_score_view(path)[1])

    def test_find_position(self):
        original = directb2s(png_bytes(960, 540, [(60, 200, 840, 220)]))
        path = self.write(original)
        result = find_position(path)
        self.assertIsNone(result.error_code, result.error_detail)
        self.assertEqual((result.position.image_w, result.position.image_h), (960, 540))
        self.assertEqual(result.position.rect, detect_dmd_rect(original))
        self.assertEqual(self.read(path), original)  # nothing written
        # Writing the found position gives the same file as detecting while applying
        self.assertEqual(process_b2s(path, backup=False, manual=result.position).rect, result.position.rect)

    def test_find_position_too_narrow(self):
        # A dark area narrower than half the image: a likely false positive, refused
        from unittest import mock
        path = self.write(directb2s(png_bytes(960, 540)))
        with mock.patch("b2s_dmd_placer.b2s_file.detect_on_image", return_value=Rect(600, 20, 300, 75)):
            result = find_position(path)
        self.assertEqual(result.error_code, "too_narrow", result)
        self.assertIsNone(result.position)
        # Half the image or more: accepted
        check_found_width(Rect(0, 0, 480, 120), 960)
        with self.assertRaises(B2SError):
            check_found_width(Rect(0, 0, 479, 120), 960)

    def test_find_position_errors(self):
        path = self.write(directb2s(png_bytes(300, 200, background=(255, 255, 255))))
        self.assertEqual(find_position(path).error_code, "not_detected")
        self.assertEqual(find_position(os.path.join(self.tmp.name, "nope.directb2s")).error_code, "io")

    def test_manual_position_pickles(self):
        # Sent to the worker processes
        import pickle
        manual = ManualPosition(Rect(1, 2, 3, 4), 5, 6)
        self.assertEqual(pickle.loads(pickle.dumps(manual)), manual)

if __name__ == "__main__":
    unittest.main()
