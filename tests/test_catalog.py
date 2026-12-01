"""Catalog, validator and upgrade-script tests. Run: python -m unittest -v"""
import datetime
import json
import unittest
from pathlib import Path

import scheme_catalog as sc
from tools.upgrade_schemes import merge

TODAY = datetime.date(2026, 11, 29)
ROOT = Path(__file__).resolve().parent.parent
ORIGINAL_IDS = {"pm-kisan", "sukanya", "apy", "mudra", "scholarship", "jandhan"}


def good(**changes):
    """A fully filled record. Test fixture only, NOT real scheme data."""
    record = {
        "id": "demo-scheme", "name": "Demo Scheme", "summary": "A demo.",
        "category": "Education and Scholarships", "state": "All India",
        "level": "central", "entry_type": "scheme", "scheme_status": "current",
        "department": "Demo Department",
        "beneficiary_groups": ["students"],
        "benefits": ["b"], "documents": ["d"], "application_steps": ["s"],
        "official_url": "https://demo.gov.in/scheme",
        "source_url": "https://demo.gov.in/source",
        "last_verified": "2026-11-01", "verification_status": "verified",
        "occupations": ["student"],
    }
    record.update(changes)
    return record


class OfficialUrlTests(unittest.TestCase):
    def test_accepts_government_hosts(self):
        for url in ("https://pmkisan.gov.in/", "https://www.nic.in/?p=1",
                    "https://a.b.gov.in/x/y", "https://www.mudra.org.in/",
                    "https://gov.in"):
            self.assertTrue(sc.is_official_url(url), url)

    def test_rejects_lookalikes_and_tricks(self):
        for url in ("http://pmkisan.gov.in/",              # not https
                    "https://pmkisan.gov.in.evil.com/",    # suffix trick
                    "https://evilgov.in/",                 # no dot boundary
                    "https://pmkisan.gov.in@evil.com/",    # userinfo trick
                    "https://user:pw@pmkisan.gov.in/",     # credentials
                    "https://pmkisan.gov.in:8443/",        # odd port
                    "https://example.com/",
                    "https://evil-mudra.org.in/",
                    " https://pmkisan.gov.in/", "https://pm kisan.gov.in/",
                    "javascript:alert(1)", "", None, 5, "https://"):
            self.assertFalse(sc.is_official_url(url), repr(url))


class CheckSchemeTests(unittest.TestCase):
    def test_complete_record_has_no_problems(self):
        r = sc.check_scheme(good(), TODAY)
        self.assertEqual((r["errors"], r["warnings"]), ([], []))

    def test_unusable_records_are_errors(self):
        for bad in (good(id="Bad Id"), good(name=""), good(summary=None), "text", None):
            self.assertTrue(sc.check_scheme(bad, TODAY)["errors"], repr(bad))

    def test_incomplete_old_record_is_only_a_warning(self):
        old = {"id": "x", "name": "X", "summary": "s", "min_age": 1}
        r = sc.check_scheme(old, TODAY)
        self.assertEqual(r["errors"], [])
        self.assertTrue(r["warnings"])

    def test_bad_values_are_warned(self):
        for field, value in (("category", "Nonsense"), ("state", "Atlantis"),
                             ("level", "world"), ("official_url", "http://x.gov.in"),
                             ("source_url", "ftp://x"), ("last_verified", "2099-01-01"),
                             ("last_verified", "01/11/2026"), ("benefits", "text"),
                             ("documents", [""]), ("verification_status", "maybe")):
            r = sc.check_scheme(good(**{field: value}), TODAY)
            self.assertTrue(r["warnings"], field)

    def test_level_and_state_must_agree(self):
        r = sc.check_scheme(good(state="Tamil Nadu", level="central"), TODAY)
        self.assertIn("level and state do not agree", r["warnings"])
        self.assertEqual(sc.check_scheme(good(state="Tamil Nadu", level="state"), TODAY)["warnings"], [])


class VerificationTests(unittest.TestCase):
    def test_full_record_is_verified(self):
        self.assertEqual(sc.effective_verification(good(), TODAY), ("verified", []))

    def test_claim_without_evidence_is_downgraded(self):
        for field, value, gap in (
                ("official_url", "http://demo.gov.in", "official_url"),
                ("official_url", "https://example.com/", "official_url"),
                ("source_url", None, "source_url"),
                ("last_verified", None, "last_verified"),
                ("last_verified", "2099-01-01", "last_verified"),
                ("scheme_status", "discontinued", "scheme_status"),
                ("department", "", "department"),
                ("benefits", [], "benefits"),
                ("documents", [], "documents"),
                ("application_steps", [], "application_steps")):
            status, gaps = sc.effective_verification(good(**{field: value}), TODAY)
            self.assertEqual(status, "unverified", field)
            self.assertIn(gap, gaps)

    def test_unverified_stays_unverified_and_hides_date(self):
        s = good(verification_status="unverified")
        info = sc.verification_info(s, TODAY)
        self.assertEqual(info["verification_status"], "unverified")
        self.assertIsNone(info["last_verified"])

    def test_invalid_link_is_never_shown(self):
        info = sc.verification_info(good(official_url="https://evil.com/"), TODAY)
        self.assertIsNone(info["official_url"])
        self.assertIn("official_url", info["missing_details"])
        view = sc.public_view(good(source_url="javascript:alert(1)"), TODAY)
        self.assertIsNone(view["source_url"])

    def test_public_view_hides_internal_notes(self):
        view = sc.public_view(good(data_notes=["internal review note"]), TODAY)
        self.assertNotIn("data_notes", view)
        self.assertNotIn("internal review note", json.dumps(view))


class DedupeTests(unittest.TestCase):
    def test_duplicate_id_and_name_dropped(self):
        a = good(id="a", name="Scheme A")
        kept, problems = sc.dedupe([
            a,
            good(id="a", name="Other"),               # same id
            good(id="b", name="  scheme-a! "),        # same name once normalised
            good(id="c", name="Scheme C"),
            "junk", {"id": "x"},
        ])
        self.assertEqual([s["id"] for s in kept], ["a", "c"])
        self.assertEqual(len(problems), 4)


class FilterTests(unittest.TestCase):
    def setUp(self):
        self.farm = good(id="farm", name="Farm Aid", summary="Support for farmers.",
                         category="Agriculture and Farmers", occupations=["farmer"],
                         beneficiary_groups=["farmers"])
        self.tn = good(id="tn", name="TN Girls", summary="Tamil Nadu help.", state="Tamil Nadu",
                       level="state", category="Women and Family Welfare",
                       occupations=["any"], beneficiary_groups=["girl child"])
        self.kl = good(id="kl", name="Kerala Aid", state="Kerala", level="state",
                       occupations=["any"])
        self.noinfo = {"id": "n", "name": "No Info", "summary": "s"}
        self.all = [self.farm, self.tn, self.kl, self.noinfo]

    def ids(self, **kw):
        return [s["id"] for s in sc.filter_schemes(self.all, **kw)]

    def test_no_filters_returns_all(self):
        self.assertEqual(len(self.ids()), 4)

    def test_category_case_insensitive(self):
        self.assertEqual(self.ids(category="agriculture and farmers"), ["farm"])

    def test_state_includes_central_by_default(self):
        self.assertEqual(self.ids(state="Tamil Nadu"), ["farm", "tn"])
        self.assertEqual(self.ids(state="Tamil Nadu", include_central=False), ["tn"])

    def test_occupation_matches_listed_or_any_but_not_missing(self):
        self.assertEqual(self.ids(occupation="farmer"), ["farm", "tn", "kl"])
        self.assertNotIn("n", self.ids(occupation="student"))

    def test_group_and_text_search(self):
        self.assertEqual(self.ids(group="Girl Child"), ["tn"])
        self.assertEqual(self.ids(q="farm"), ["farm"])
        self.assertEqual(self.ids(q="tamil nadu"), ["tn"])
        self.assertEqual(self.ids(q="nothing matches this"), [])

    def test_filters_combine(self):
        self.assertEqual(self.ids(category="Agriculture and Farmers", state="Kerala"), ["farm"])


class UpgradeScriptTests(unittest.TestCase):
    OLD = [{"id": "apy", "name": "My Own Name", "summary": "My text", "min_age": 18,
            "max_age": 40, "max_income": None, "occupations": ["any"], "gender": "any"},
           {"id": "custom", "name": "Custom", "summary": "s"},
           "junk"]

    def test_existing_values_never_overwritten(self):
        new, changed, unknown = merge(self.OLD)
        self.assertEqual(new[0]["name"], "My Own Name")
        self.assertEqual(new[0]["summary"], "My text")
        self.assertEqual(new[0]["min_age"], 18)
        self.assertIn("department", new[0])
        self.assertEqual(unknown, ["custom"])
        self.assertEqual(new[2], "junk")

    def test_idempotent_and_always_unverified(self):
        once, _, _ = merge(self.OLD)
        twice, changed, _ = merge(once)
        self.assertEqual(once, twice)
        self.assertEqual(changed, [])
        for s in once[:2]:
            self.assertEqual(s["verification_status"], "unverified")
            self.assertIsNone(s["last_verified"])


class BundledDataTests(unittest.TestCase):
    """Checks the real schemes.json (run tools/upgrade_schemes.py first)."""

    @classmethod
    def setUpClass(cls):
        cls.raw = json.loads((ROOT / "schemes.json").read_text(encoding="utf-8"))

    def test_original_schemes_still_present(self):
        self.assertTrue(ORIGINAL_IDS <= {s["id"] for s in self.raw})

    def test_no_unusable_or_duplicate_records(self):
        kept, problems = sc.dedupe(self.raw)
        self.assertEqual(problems, [])
        self.assertEqual(len(kept), len(self.raw))

    def test_existing_eligibility_fields_intact(self):
        for s in self.raw:
            if s["id"] not in ORIGINAL_IDS:
                continue                     # new records may omit eligibility numbers
            for key in ("min_age", "max_age", "max_income", "occupations", "gender"):
                self.assertIn(key, s, "%s lost %s" % (s["id"], key))

    def test_all_links_are_official_https(self):
        for s in self.raw:
            if s.get("official_url") is not None:
                self.assertTrue(sc.is_official_url(s["official_url"]), s["id"])
            if s.get("source_url") is not None:
                self.assertTrue(sc.is_https_url(s["source_url"]), s["id"])

    def test_nothing_is_claimed_verified_without_evidence(self):
        for s in self.raw:
            status, _ = sc.effective_verification(s)
            if s.get("verification_status") == "verified":
                self.assertEqual(status, "verified", s["id"])

    def test_no_record_has_structural_warnings(self):
        for s in self.raw:
            self.assertEqual(sc.check_scheme(s)["warnings"], [], s["id"])


if __name__ == "__main__":
    unittest.main()
