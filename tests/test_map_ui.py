"""Tests for the map screen: layout, page wiring and script behaviour."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

import scheme_catalog as sc
from app import app

ROOT = Path(__file__).resolve().parent.parent
JS = (ROOT / "static" / "map.js").read_text(encoding="utf-8")
PAGE = (ROOT / "templates" / "index.html").read_text(encoding="utf-8")


class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.cells = [(c, int(x), int(y)) for c, x, y in
                      re.findall(r'\["([A-Z]{2})",(\d+),(\d+)\]', JS)]

    def test_layout_has_every_state_once(self):
        codes = [c for c, _, _ in self.cells]
        self.assertEqual(len(codes), 36)
        self.assertEqual(set(codes), set(sc.STATE_CODES.values()))

    def test_no_two_tiles_share_a_cell(self):
        positions = [(x, y) for _, x, y in self.cells]
        self.assertEqual(len(set(positions)), len(positions))

    def test_grid_fits_the_page_grid(self):
        self.assertLessEqual(max(x for _, x, _ in self.cells), 9)    # 10 columns in the CSS
        self.assertIn("repeat(10,", PAGE)


class WiringTests(unittest.TestCase):
    def test_elements_and_script_order(self):
        for ident in ("map-grid", "map-select", "map-district-box", "map-district",
                      "map-status", "map-list"):
            self.assertIn('id="%s"' % ident, PAGE)
        order = [PAGE.index(s) for s in ("/static/i18n/ur.js", "/static/i18n/schemes.js",
                                         "var currentLang", "/static/chat.js", "/static/map.js")]
        self.assertEqual(order, sorted(order))

    def test_map_does_not_flip_in_right_to_left_languages(self):
        self.assertIn("direction:ltr", PAGE)

    def test_status_line_is_not_overwritten_by_language_switch(self):
        # an element with data-t is reset to its key text on every language change
        self.assertNotRegex(PAGE, r'id="map-status"[^>]*data-t=')

    def test_every_text_key_used_exists_in_english(self):
        english = (ROOT / "static" / "i18n" / "en.js").read_text(encoding="utf-8")
        used = set(re.findall(r't\("(\w+)"\)', JS)) | set(re.findall(r'data-t="(map\w+)"', PAGE))
        missing = [k for k in used if not re.search(r"^\s*%s:" % k, english, re.M)]
        self.assertEqual(missing, [])

    def test_script_never_writes_html(self):
        src = re.sub(r"/\*.*?\*/", "", JS, flags=re.S)
        for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            self.assertNotIn(banned, src)

    def test_static_files_are_served(self):
        client = app.test_client()
        for name in ("map.js", "i18n/schemes.js"):
            r = client.get("/static/" + name)
            self.assertEqual(r.status_code, 200, name)
            r.close()

    def test_scheme_translations_cover_every_new_record_in_four_languages(self):
        text = (ROOT / "static" / "i18n" / "schemes.js").read_text(encoding="utf-8")
        for sid in ("tn-pudhumai-penn", "tn-tamil-pudhalvan", "tn-magalir-urimai"):
            block = text[text.index('"%s"' % sid):]
            for code in ("en", "ta", "hi", "ur"):
                self.assertRegex(block[:900], r'"%s":\s*\["[^"]+",\s*"[^"]+"\]' % code, (sid, code))


class MapScriptTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_map_script_behaviour_in_a_fake_page(self):
        out = subprocess.run(["node", str(ROOT / "tests" / "map_harness.js")],
                             capture_output=True, text=True, timeout=60)
        results = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertNotIn("harness_crashed", results, out.stderr)
        failed = [name for name, ok in results.items() if ok is not True]
        self.assertEqual(failed, [])
        self.assertGreaterEqual(len(results), 25)


if __name__ == "__main__":
    unittest.main()
