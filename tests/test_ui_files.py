"""Tests for the language files, page wiring and chat screen script."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from app import app

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "static"
CODES = ("en", "ta", "hi", "ur")
SCRIPT_RANGE = {"ta": "\u0b80-\u0bff", "hi": "\u0900-\u097f", "ur": "\u0600-\u06ff"}


def read(path):
    return Path(path).read_text(encoding="utf-8")   # fails loudly if not UTF-8


def keys_of(code):
    text = read(STATIC / "i18n" / ("%s.js" % code))
    return dict(re.findall(r'^\s*(\w+):("(?:[^"\\]|\\.)*")', text, re.M))


class LanguageFileTests(unittest.TestCase):
    def test_every_language_has_the_same_keys(self):
        reference = set(keys_of("en"))
        self.assertGreaterEqual(len(reference), 10)
        for code in CODES:
            self.assertEqual(set(keys_of(code)), reference, code)

    def test_values_are_not_empty_and_use_the_right_script(self):
        for code in ("ta", "hi", "ur"):
            for key, raw in keys_of(code).items():
                value = json.loads(raw)
                self.assertTrue(value.strip(), "%s.%s empty" % (code, key))
                self.assertRegex(value, "[%s]" % SCRIPT_RANGE[code], "%s.%s" % (code, key))

    def test_files_only_add_keys_to_their_own_language(self):
        for code in CODES:
            text = read(STATIC / "i18n" / ("%s.js" % code))
            self.assertIn("Object.assign(LANG.%s," % code, text)

    def test_every_key_used_in_the_page_exists_in_english(self):
        page = read(ROOT / "templates" / "index.html")
        used = set(re.findall(r'data-t="(chat\w+)"', page))
        self.assertTrue(used)
        self.assertLessEqual(used, set(keys_of("en")))


class PageWiringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = read(ROOT / "templates" / "index.html")

    def test_script_order(self):
        order = [self.page.index(s) for s in (
            '/static/lang.js', '/static/i18n/en.js', '/static/i18n/ur.js',
            'var currentLang', '/static/apply.js', '/static/chat.js')]
        self.assertEqual(order, sorted(order))

    def test_chat_elements_exist(self):
        for ident in ("chat-log", "chat-input", "chat-send", "chat-mode"):
            self.assertIn('id="%s"' % ident, self.page)
        self.assertIn('maxlength="600"', self.page)

    def test_missing_translations_fall_back_to_english(self):
        self.assertIn("LANG.en[key]", self.page)
        self.assertNotIn("LANG[code][el.getAttribute", self.page)

    def test_existing_features_still_wired(self):
        for needle in ('onchange="setLang(this.value)"', 'onclick="findSchemes()"',
                       'document.body.dir = (code === "ur")', 'id="results"',
                       'window.onLangChange(code)'):
            self.assertIn(needle, self.page)

    def test_static_files_are_served(self):
        client = app.test_client()
        for name in ["chat.js"] + ["i18n/%s.js" % c for c in CODES]:
            r = client.get("/static/" + name)
            self.assertEqual(r.status_code, 200, name)
            r.close()


class ChatScriptTests(unittest.TestCase):
    def test_chat_script_never_writes_html(self):
        src = read(STATIC / "chat.js")
        src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)      # ignore comments
        src = re.sub(r"(?m)^\s*//.*$|\s//[^\n]*$", "", src)
        for banned in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval("):
            self.assertNotIn(banned, src)
        self.assertIn("textContent", src)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_chat_script_behaviour_in_a_fake_page(self):
        out = subprocess.run(["node", str(ROOT / "tests" / "chat_harness.js")],
                             capture_output=True, text=True, timeout=60)
        results = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertNotIn("harness_crashed", results, out.stderr)
        failed = [name for name, ok in results.items() if ok is not True]
        self.assertEqual(failed, [])
        self.assertGreaterEqual(len(results), 15)


if __name__ == "__main__":
    unittest.main()
