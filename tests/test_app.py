"""Route tests. Run: python -m unittest -v"""
import unittest
from pathlib import Path

from app import app


class RouteTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def test_homepage_loads(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"SchemeSathi", r.data)

    def test_homepage_does_not_default_blank_fields_to_zero(self):
        html = Path(app.root_path, "templates", "index.html").read_text(encoding="utf-8")
        self.assertNotIn("|| 0", html)

    def test_legacy_check_blank_does_not_invent_matches(self):
        r = self.client.get("/check")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), [])

    def test_legacy_check_partial_input_marked_as_needing_info(self):
        found = {s["id"]: s["status"] for s in self.client.get("/check?age=20").get_json()}
        # scholarship also has income and occupation rules we were not given
        self.assertEqual(found.get("scholarship"), "possibly_eligible_more_info")
        # apy's only recorded rule is age, which is satisfied
        self.assertEqual(found.get("apy"), "potentially_eligible")
        self.assertNotIn("sukanya", found)

    def test_legacy_check_keeps_original_shape(self):
        r = self.client.get("/check?age=20&income=100000&occupation=student&gender=male")
        ids = [s["id"] for s in r.get_json()]
        self.assertIn("scholarship", ids)
        self.assertNotIn("sukanya", ids)
        self.assertIn("min_age", r.get_json()[0])

    def test_legacy_check_invalid_input_is_400_not_500(self):
        for q in ("age=abc", "income=-1", "age=999", "income=nan"):
            self.assertEqual(self.client.get("/check?" + q).status_code, 400, q)

    def test_api_check_get_and_post(self):
        r = self.client.get("/api/check?age=20&occupation=student")
        data = r.get_json()
        self.assertEqual(r.status_code, 200)
        self.assertIn("preliminary", data["disclaimer"])
        self.assertEqual(data["provided"], ["age", "occupation"])
        r2 = self.client.post("/api/check", json={"age": 20, "occupation": "student"})
        self.assertEqual(r2.get_json()["results"], data["results"])

    def test_api_check_rejects_bad_json_and_bad_values(self):
        self.assertEqual(self.client.post("/api/check", data="nope").status_code, 400)
        self.assertEqual(self.client.post("/api/check", json=[1]).status_code, 400)
        r = self.client.post("/api/check", json={"age": "x"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("age", r.get_json()["fields"])

    def test_oversized_request_rejected(self):
        r = self.client.post("/api/check", data="x" * (70 * 1024),
                             content_type="application/json")
        self.assertEqual(r.status_code, 413)

    def test_api_schemes_lists_and_filters(self):
        data = self.client.get("/api/schemes").get_json()
        self.assertEqual(data["count"], len(data["schemes"]))
        self.assertGreaterEqual(data["count"], 6)
        farm = self.client.get("/api/schemes?occupation=farmer").get_json()
        ids = [s["id"] for s in farm["schemes"]]
        self.assertIn("pm-kisan", ids)          # lists farmer
        self.assertIn("apy", ids)               # open to any occupation
        self.assertNotIn("mudra", ids)          # business only
        self.assertNotIn("scholarship", ids)    # students only
        self.assertIn("Agriculture and Farmers", data["filters"]["categories"])
        tn = self.client.get("/api/schemes?state=Tamil%20Nadu&include_central=0").get_json()
        self.assertEqual(sorted(x["id"] for x in tn["schemes"]),
                         ["tn-magalir-urimai", "tn-pudhumai-penn", "tn-tamil-pudhalvan"])

    def test_api_schemes_never_shows_verified_or_internal_notes(self):
        data = self.client.get("/api/schemes").get_json()
        for s in data["schemes"]:
            self.assertEqual(s["verification_status"], "unverified")
            self.assertIsNone(s["last_verified"])
            self.assertNotIn("data_notes", s)
            self.assertIn("documents", s["missing_details"])

    def test_api_schemes_detail_and_404(self):
        r = self.client.get("/api/schemes/apy")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["name"], "Atal Pension Yojana")
        self.assertEqual(self.client.get("/api/schemes/nope").status_code, 404)

    def test_api_schemes_rejects_huge_search_text(self):
        self.assertEqual(self.client.get("/api/schemes?q=" + "a" * 101).status_code, 400)

    def test_api_check_results_carry_catalog_links_and_status(self):
        r = self.client.get("/api/check?age=30").get_json()
        by_id = {x["id"]: x for x in r["results"]}
        self.assertEqual(by_id["pm-kisan"]["official_url"], "https://pmkisan.gov.in/")
        self.assertIsNone(by_id["sukanya"]["official_url"])
        for x in r["results"]:
            self.assertEqual(x["verification_status"], "unverified")


if __name__ == "__main__":
    unittest.main()
