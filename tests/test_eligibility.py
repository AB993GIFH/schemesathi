"""Tests for the eligibility engine. Run: python -m unittest -v"""
import unittest

from eligibility import (
    STATUS_ELIGIBLE, STATUS_INELIGIBLE, STATUS_NEEDS_INFO, STATUS_UNDETERMINED,
    ProfileError, evaluate_all, evaluate_scheme, parse_profile,
)

# Test fixtures only. They are NOT verified scheme data.
STUDENT = {"id": "s", "name": "Student Aid", "min_age": 14, "max_age": 40,
           "max_income": 250000, "occupations": ["student"], "gender": "any"}
GIRL = {"id": "g", "name": "Girl Child Plan", "min_age": 0, "max_age": 10,
        "max_income": None, "occupations": ["any"], "gender": "female"}
FARMER = {"id": "f", "name": "Farm Support", "min_age": 18, "max_age": 120,
          "max_income": None, "occupations": ["farmer"], "gender": "any"}
OPEN = {"id": "o", "name": "Open Scheme", "occupations": ["any"], "gender": "any"}


def status(scheme, **raw):
    return evaluate_scheme(scheme, parse_profile(raw))["status"]


class ParseProfileTests(unittest.TestCase):
    def test_blank_fields_are_left_out_not_zero(self):
        self.assertEqual(parse_profile({"age": "", "income": None}), {})
        self.assertEqual(parse_profile({}), {})

    def test_valid_values(self):
        p = parse_profile({"age": "20", "income": "150000", "occupation": " Student ",
                           "gender": "Female"})
        self.assertEqual(p, {"age": 20, "income": 150000.0,
                             "occupation": "student", "gender": "female"})

    def test_zero_income_is_a_real_value(self):
        self.assertEqual(parse_profile({"income": "0"}), {"income": 0.0})

    def test_other_gender_stays_unknown(self):
        self.assertEqual(parse_profile({"gender": "other"}), {})

    def test_invalid_values_rejected(self):
        for bad in ({"age": "abc"}, {"age": "-1"}, {"age": "121"}, {"age": "20.5"},
                    {"age": True}, {"income": "-5"}, {"income": "nan"},
                    {"income": "inf"}, {"income": "1e99"}, {"occupation": "x" * 41}):
            with self.assertRaises(ProfileError, msg=str(bad)):
                parse_profile(bad)

    def test_all_errors_reported_together(self):
        with self.assertRaises(ProfileError) as ctx:
            parse_profile({"age": "x", "income": "y"})
        self.assertEqual(set(ctx.exception.errors), {"age", "income"})


class EvaluateTests(unittest.TestCase):
    def test_missing_info_is_never_a_match(self):
        # The original bug: blank age became 0 and matched a child scheme.
        self.assertEqual(status(GIRL), STATUS_UNDETERMINED)
        self.assertEqual(status(STUDENT), STATUS_UNDETERMINED)
        self.assertNotEqual(status(OPEN), STATUS_ELIGIBLE)

    def test_all_criteria_met(self):
        self.assertEqual(status(STUDENT, age=20, income=100000, occupation="student"),
                         STATUS_ELIGIBLE)

    def test_some_unknown_needs_info(self):
        r = evaluate_scheme(STUDENT, parse_profile({"age": 20, "occupation": "student"}))
        self.assertEqual(r["status"], STATUS_NEEDS_INFO)
        self.assertEqual([c["criterion"] for c in r["unknown"]], ["income"])
        self.assertEqual({c["criterion"] for c in r["satisfied"]}, {"age", "occupation"})

    def test_mismatch_gives_reason(self):
        r = evaluate_scheme(STUDENT, parse_profile({"age": 45, "income": 100000,
                                                    "occupation": "student"}))
        self.assertEqual(r["status"], STATUS_INELIGIBLE)
        self.assertEqual(r["mismatches"][0]["criterion"], "age")
        self.assertIn("above", r["mismatches"][0]["reason"])

    def test_mismatch_beats_unknown(self):
        self.assertEqual(status(STUDENT, income=900000), STATUS_INELIGIBLE)

    def test_boundaries_are_inclusive(self):
        for age in (14, 40):
            self.assertEqual(status(STUDENT, age=age, income=250000, occupation="student"),
                             STATUS_ELIGIBLE)
        self.assertEqual(status(STUDENT, age=13), STATUS_INELIGIBLE)
        self.assertEqual(status(STUDENT, income=250001), STATUS_INELIGIBLE)

    def test_zero_income_passes_a_cap(self):
        self.assertEqual(status(STUDENT, age=20, income=0, occupation="student"),
                         STATUS_ELIGIBLE)

    def test_gender_other_is_unknown_not_excluded(self):
        self.assertEqual(status(GIRL, age=5, gender="other"), STATUS_NEEDS_INFO)
        self.assertEqual(status(GIRL, age=5, gender="male"), STATUS_INELIGIBLE)
        self.assertEqual(status(GIRL, age=5, gender="female"), STATUS_ELIGIBLE)

    def test_occupation_mismatch(self):
        self.assertEqual(status(FARMER, age=30, occupation="student"), STATUS_INELIGIBLE)

    def test_scheme_without_recorded_criteria_cannot_be_determined(self):
        self.assertEqual(status({"id": "x", "name": "Bare"}, age=30), STATUS_UNDETERMINED)

    def test_malformed_scheme_data_does_not_crash_or_match(self):
        bad = {"id": "b", "name": "Bad", "min_age": "abc", "max_age": 40,
               "max_income": "lots", "occupations": "student", "gender": 5}
        r = evaluate_scheme(bad, parse_profile({"age": 20, "income": 1, "occupation": "student",
                                                "gender": "male"}))
        self.assertNotEqual(r["status"], STATUS_ELIGIBLE)
        self.assertEqual(len(r["data_issues"]), 4)

    def test_engine_does_not_report_verification_or_links(self):
        # Those come from scheme_catalog, which checks them.
        r = evaluate_scheme(dict(OPEN, verification_status="verified",
                                 official_url="https://example.gov.in/"), {})
        for key in ("verification_status", "official_url", "last_verified", "department"):
            self.assertNotIn(key, r)

    def test_results_ordered_best_first_and_skip_junk(self):
        profile = parse_profile({"age": 20, "income": 100000, "occupation": "student"})
        results = evaluate_all([FARMER, "junk", OPEN, STUDENT], profile)
        # eligible, then cannot-be-determined, then ineligible; junk skipped
        self.assertEqual([r["id"] for r in results], ["s", "o", "f"])


if __name__ == "__main__":
    unittest.main()
