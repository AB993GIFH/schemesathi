"""Tests for state counts, district filtering and the Tamil Nadu records."""
import unittest

import scheme_catalog as sc
from app import app
from eligibility import STATUS_UNDETERMINED, evaluate_scheme, parse_profile
from tools.upgrade_schemes import NEW_SCHEMES, merge

TN_IDS = ["tn-magalir-urimai", "tn-pudhumai-penn", "tn-tamil-pudhalvan"]


def rec(sid, state="All India", level="central", **extra):
    return dict({"id": sid, "name": sid.title(), "summary": "s", "state": state,
                 "level": level}, **extra)


class MapSummaryTests(unittest.TestCase):
    def test_codes_cover_every_state_exactly_once(self):
        self.assertEqual(set(sc.STATE_CODES), set(sc.STATES) - {sc.ALL_INDIA})
        self.assertEqual(len(set(sc.STATE_CODES.values())), len(sc.STATE_CODES))
        self.assertEqual(len(sc.STATE_CODES), 36)

    def test_national_counts_everywhere_state_only_at_home(self):
        data = [rec("n1"), rec("n2"), rec("t1", "Tamil Nadu", "state"),
                rec("k1", "Kerala", "state")]
        result = sc.map_summary(data)
        rows = {r["name"]: r for r in result["states"]}
        self.assertEqual(result["national_count"], 2)
        self.assertEqual((rows["Tamil Nadu"]["state_count"], rows["Tamil Nadu"]["total"]), (1, 3))
        self.assertEqual(rows["Kerala"]["total"], 3)
        self.assertEqual(rows["Goa"]["total"], 2)
        self.assertEqual(len(result["states"]), 36)

    def test_records_without_state_or_level_are_not_counted(self):
        result = sc.map_summary([{"id": "old", "name": "Old", "summary": "s"}])
        self.assertEqual(result["national_count"], 0)
        self.assertTrue(all(r["total"] == 0 for r in result["states"]))

    def test_districts_are_collected_per_state(self):
        data = [rec("a", "Tamil Nadu", "state", districts=["Chennai", "Madurai"]),
                rec("b", "Tamil Nadu", "state", districts=["Chennai", "Salem"]),
                rec("c", "Kerala", "state")]
        rows = {r["name"]: r for r in sc.map_summary(data)["states"]}
        self.assertEqual(rows["Tamil Nadu"]["districts"], ["Chennai", "Madurai", "Salem"])
        self.assertEqual(rows["Kerala"]["districts"], [])


class DistrictFilterTests(unittest.TestCase):
    def setUp(self):
        self.whole = rec("whole", "Tamil Nadu", "state")
        self.chennai = rec("chennai", "Tamil Nadu", "state", districts=["Chennai"])
        self.national = rec("national")
        self.all = [self.whole, self.chennai, self.national]

    def ids(self, **kw):
        return [s["id"] for s in sc.filter_schemes(self.all, **kw)]

    def test_district_keeps_whole_state_and_national_schemes(self):
        self.assertEqual(self.ids(state="Tamil Nadu", district="chennai"),
                         ["whole", "chennai", "national"])

    def test_other_district_drops_district_limited_scheme(self):
        self.assertEqual(self.ids(state="Tamil Nadu", district="Madurai"), ["whole", "national"])

    def test_districts_validated(self):
        self.assertEqual(sc.check_scheme(dict(self.chennai, category="Housing",
                                              scheme_status="current"))["warnings"], [])
        bad = sc.check_scheme(dict(self.chennai, districts="Chennai"))
        self.assertIn("districts must be a list of non-empty text", bad["warnings"])
        odd = sc.check_scheme(rec("x", districts=["Chennai"]))
        self.assertIn("districts are listed but the scheme is for All India", odd["warnings"])


class TamilNaduRecordTests(unittest.TestCase):
    def test_records_are_valid_but_never_claim_to_be_verified_or_current(self):
        self.assertEqual(sorted(r["id"] for r in NEW_SCHEMES), TN_IDS)
        for r in NEW_SCHEMES:
            self.assertEqual(sc.check_scheme(r)["errors"], [], r["id"])
            self.assertEqual(sc.check_scheme(r)["warnings"], [], r["id"])
            self.assertEqual(r["state"], "Tamil Nadu")
            self.assertEqual(r.get("scheme_status"), "unconfirmed")
            self.assertNotEqual(r.get("verification_status", "unverified"), "verified")
            self.assertEqual(r.get("benefits", []), [])        # no amounts invented
            if r.get("official_url"):
                self.assertTrue(sc.is_official_url(r["official_url"]), r["id"])

    def test_eligibility_checker_cannot_call_them_eligible(self):
        profile = parse_profile({"age": 20, "occupation": "student", "gender": "female",
                                 "income": 1000})
        for r in NEW_SCHEMES:
            self.assertEqual(evaluate_scheme(r, profile)["status"], STATUS_UNDETERMINED)

    def test_merge_adds_them_once_and_never_overwrites(self):
        once, changed, unknown = merge([])
        self.assertEqual(sorted(changed), TN_IDS)
        self.assertEqual(unknown, [])
        edited = [dict(once[0], name="My own name")] + once[1:]
        again, changed2, _ = merge(edited)
        self.assertEqual(changed2, [])
        self.assertEqual(again[0]["name"], "My own name")
        self.assertEqual(len(again), 3)


class MapRouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_api_map(self):
        data = self.client.get("/api/map").get_json()
        rows = {r["name"]: r for r in data["states"]}
        self.assertEqual(len(rows), 36)
        self.assertEqual(data["national_count"], 6)
        self.assertEqual(rows["Tamil Nadu"]["state_count"], 3)
        self.assertEqual(rows["Tamil Nadu"]["total"], 9)
        self.assertEqual(rows["Kerala"]["total"], 6)

    def test_state_list_matches_map_count(self):
        data = self.client.get("/api/schemes?state=Tamil%20Nadu").get_json()
        self.assertEqual(data["count"], 9)
        statuses = {s["id"]: s["scheme_status"] for s in data["schemes"]}
        self.assertEqual(statuses["tn-pudhumai-penn"], "unconfirmed")
        self.assertEqual(statuses["pm-kisan"], "current")
        for s in data["schemes"]:
            self.assertEqual(s["verification_status"], "unverified")
            self.assertNotIn("data_notes", s)

    def test_district_parameter_is_accepted(self):
        r = self.client.get("/api/schemes?state=Tamil%20Nadu&district=Chennai")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["count"], 9)     # none are district-limited yet

    def test_unconfirmed_status_is_told_to_chat_users(self):
        data = self.client.post("/api/chat", json={"message": "scholarship for girl students"}).get_json()
        self.assertIn("tn-pudhumai-penn", data["scheme_ids"])
        self.assertIn("not confirmed", data["reply"])


if __name__ == "__main__":
    unittest.main()
