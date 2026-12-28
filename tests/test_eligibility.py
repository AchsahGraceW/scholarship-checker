"""
Unit tests for the rule-based eligibility engine (report sections 5.4 and 6.1).

Run from project root:
    python -m unittest discover -s tests -v
"""

import os
import sys
import unittest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from database.seed_data import DEMO_SCHEMES
from eligibility_engine import evaluate_all_schemes, evaluate_scheme, is_eligible, summarize_results

SCHEMES = {scheme["scheme_code"]: scheme for scheme in DEMO_SCHEMES}

STUDENT = {
    "age": 21,
    "gender": "Female",
    "category": "OBC",
    "state": "Karnataka",
    "area_type": "Urban",
    "education_level": "Undergraduate",
    "course": "B.E. / B.Tech",
    "marks": 84.5,
    "income": 220000,
    "occupation": "Salaried (Private)",
    "first_graduate": True,
}


def status(code, **changes):
    return evaluate_scheme({**STUDENT, **changes}, SCHEMES[code])["status"]


class TestEligibilityEngine(unittest.TestCase):

    def test_scheme_matches_only_when_every_rule_passes(self):
        rules = [("state", "=", "Karnataka"), ("income", "<=", "250000"), ("marks", ">=", "60")]
        self.assertTrue(is_eligible(STUDENT, rules))
        for change in ({"state": "Kerala"}, {"income": 250001}, {"marks": 59.9}):
            self.assertFalse(is_eligible({**STUDENT, **change}, rules), change)

    def test_limits_are_inclusive(self):
        rules = [("income", "<=", "250000"), ("marks", ">=", "60")]
        self.assertTrue(is_eligible({"income": 250000, "marks": 60}, rules))

    def test_missing_or_invalid_field_is_not_satisfied(self):
        for marks in (None, "", "abc", "nan"):
            self.assertFalse(is_eligible({"marks": marks}, [("marks", ">=", "0")]), marks)

    def test_in_operator_ignores_case(self):
        rules = [("category", "in", "SC, ST, OBC")]
        self.assertTrue(is_eligible({"category": "obc"}, rules))
        self.assertFalse(is_eligible({"category": "General"}, rules))

    def test_failing_one_mandatory_rule_is_not_eligible(self):
        self.assertEqual(status("DEMO-AICTE-GIRLS"), "Eligible")
        self.assertEqual(status("DEMO-AICTE-GIRLS", gender="Male"), "Not Eligible")
        self.assertEqual(status("DEMO-NSP-CSSS", income=1000000), "Not Eligible")
        self.assertEqual(status("DEMO-NSP-CSSS", marks=40), "Not Eligible")
        self.assertEqual(status("DEMO-KA-SSP", state="Kerala"), "Not Eligible")

    def test_rural_first_graduate_scheme(self):
        rural = {"area_type": "Rural", "occupation": "Agriculture / Farmer"}
        self.assertEqual(status("DEMO-KA-RURAL", **rural), "Eligible")
        self.assertEqual(status("DEMO-KA-RURAL"), "Not Eligible")
        self.assertEqual(status("DEMO-KA-RURAL", **rural, first_graduate=False), "Not Eligible")

    def test_age_occupation_and_course_are_checked(self):
        self.assertEqual(status("DEMO-UMANG-DIGITAL", age=30), "Eligible")
        self.assertEqual(status("DEMO-UMANG-DIGITAL", age=31), "Not Eligible")
        self.assertEqual(status("DEMO-KA-RURAL", area_type="Rural"), "Not Eligible")
        self.assertEqual(status("DEMO-AICTE-GIRLS", course="B.Com"), "Not Eligible")

    def test_results_explain_passed_and_failed_conditions(self):
        result = evaluate_scheme({**STUDENT, "income": 300000}, SCHEMES["DEMO-KA-SSP"])
        self.assertIn("at most ₹250,000", result["failed_criteria"][0])
        self.assertEqual(len(result["passed_criteria"]) + 1, len(SCHEMES["DEMO-KA-SSP"]["rules"]))

    def test_eligible_schemes_are_listed_first(self):
        results = evaluate_all_schemes(STUDENT, DEMO_SCHEMES)
        summary = summarize_results(results)
        self.assertEqual(summary["total"], len(DEMO_SCHEMES))
        self.assertEqual(summary["eligible"] + summary["not_eligible"], len(DEMO_SCHEMES))
        statuses = [r["status"] for r in results]
        self.assertEqual(statuses, sorted(statuses, key=lambda s: s != "Eligible"))


if __name__ == "__main__":
    unittest.main()
