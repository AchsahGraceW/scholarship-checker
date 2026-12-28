"""
Automated Unit Tests for ScholarConnect (Phase 5 Testing).

Tests the pure Python rule-based eligibility engine against all seeded
demonstration schemes across diverse student profiles, boundary conditions,
and missing-input scenarios.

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
from eligibility_engine import evaluate_all_schemes, evaluate_scheme, summarize_results


def get_scheme(code):
    for s in DEMO_SCHEMES:
        if s["scheme_code"] == code:
            return s
    raise KeyError(f"Scheme code not found: {code}")


class TestEligibilityEngine(unittest.TestCase):
    """Test core rule-based eligibility matching logic."""

    def test_karnataka_obc_female_ug_profile(self):
        student = {
            "age": 21,
            "gender": "Female",
            "category": "OBC",
            "state": "Karnataka",
            "area_type": "Urban",
            "education_level": "Undergraduate",
            "percentage": 84.5,
            "annual_income": 220000,
            "first_graduate": True,
        }
        # Should be Eligible for Central Sector Merit, KA SSP, AICTE Girls, Vidyasiri, Merit Grant, UMANG
        self.assertEqual(evaluate_scheme(student, get_scheme("DEMO-NSP-CSSS"))["status"], "Eligible")
        self.assertEqual(evaluate_scheme(student, get_scheme("DEMO-KA-SSP"))["status"], "Eligible")
        self.assertEqual(evaluate_scheme(student, get_scheme("DEMO-AICTE-GIRLS"))["status"], "Eligible")
        self.assertEqual(evaluate_scheme(student, get_scheme("DEMO-MERIT-NMMSS"))["status"], "Eligible")
        # Urban student should not match Rural-only scheme
        rural_result = evaluate_scheme(student, get_scheme("DEMO-KA-RURAL"))
        self.assertIn(rural_result["status"], ("Partially Eligible", "Not Eligible"))
        self.assertTrue(any("Rural" in f for f in rural_result["failed_criteria"]))

    def test_income_boundary_condition(self):
        scheme = get_scheme("DEMO-NSP-CSSS")  # max_annual_income = 450000
        base = {
            "gender": "Male",
            "category": "General",
            "state": "Karnataka",
            "area_type": "Urban",
            "education_level": "Undergraduate",
            "percentage": 85,
            "first_graduate": False,
        }
        exact = dict(base, annual_income=450000)
        over = dict(base, annual_income=450001)
        self.assertEqual(evaluate_scheme(exact, scheme)["status"], "Eligible")
        self.assertNotEqual(evaluate_scheme(over, scheme)["status"], "Eligible")

    def test_marks_boundary_condition(self):
        scheme = get_scheme("DEMO-MERIT-NMMSS")  # min_percentage = 75
        base = {
            "gender": "Male",
            "category": "General",
            "state": "Tamil Nadu",
            "area_type": "Urban",
            "education_level": "Undergraduate",
            "annual_income": 200000,
        }
        self.assertEqual(evaluate_scheme(dict(base, percentage=75), scheme)["status"], "Eligible")
        self.assertNotEqual(evaluate_scheme(dict(base, percentage=74.9), scheme)["status"], "Eligible")

    def test_gender_restriction_for_girls_scheme(self):
        scheme = get_scheme("DEMO-AICTE-GIRLS")
        male_student = {
            "gender": "Male",
            "category": "OBC",
            "state": "Karnataka",
            "education_level": "Undergraduate",
            "percentage": 90,
            "annual_income": 150000,
        }
        res = evaluate_scheme(male_student, scheme)
        self.assertTrue(any("Female" in msg for msg in res["failed_criteria"]))

    def test_state_restriction_excludes_non_karnataka(self):
        scheme = get_scheme("DEMO-KA-SSP")
        mh_student = {
            "gender": "Female",
            "category": "SC",
            "state": "Maharashtra",
            "education_level": "Undergraduate",
            "percentage": 80,
            "annual_income": 100000,
        }
        res = evaluate_scheme(mh_student, scheme)
        self.assertTrue(any("Karnataka" in msg for msg in res["failed_criteria"]))

    def test_rural_first_graduate_full_match(self):
        scheme = get_scheme("DEMO-KA-RURAL")
        student = {
            "gender": "Male",
            "category": "General",
            "state": "Karnataka",
            "area_type": "Rural",
            "education_level": "Undergraduate",
            "percentage": 68,
            "annual_income": 180000,
            "first_graduate": True,
        }
        res = evaluate_scheme(student, scheme)
        self.assertEqual(res["status"], "Eligible")
        self.assertEqual(res["match_score"], 100)

    def test_minority_scheme_requires_minority_category(self):
        scheme = get_scheme("DEMO-NSP-MINORITY")
        non_minority = {
            "gender": "Female",
            "category": "General",
            "state": "Karnataka",
            "education_level": "Undergraduate",
            "percentage": 88,
            "annual_income": 120000,
        }
        minority = dict(non_minority, category="Minority")
        self.assertEqual(evaluate_scheme(minority, scheme)["status"], "Eligible")
        self.assertNotEqual(evaluate_scheme(non_minority, scheme)["status"], "Eligible")

    def test_missing_fields_marked_partially_eligible(self):
        scheme = get_scheme("DEMO-NSP-CSSS")
        partial_student = {
            "state": "Karnataka",
            "education_level": "Undergraduate",
            "category": "OBC",
            "gender": "Female",
            # annual_income and percentage intentionally missing
        }
        res = evaluate_scheme(partial_student, scheme)
        self.assertEqual(res["status"], "Partially Eligible")
        self.assertGreater(len(res["missing_info"]), 0)

    def test_evaluate_all_and_summarize_sorting(self):
        student = {
            "gender": "Female",
            "category": "OBC",
            "state": "Karnataka",
            "area_type": "Urban",
            "education_level": "Undergraduate",
            "percentage": 82,
            "annual_income": 200000,
            "first_graduate": False,
        }
        all_results = evaluate_all_schemes(student, DEMO_SCHEMES)
        summary = summarize_results(all_results)
        self.assertEqual(summary["total"], len(DEMO_SCHEMES))
        self.assertEqual(
            summary["eligible"] + summary["partial"] + summary["not_eligible"],
            len(DEMO_SCHEMES),
        )
        # Ensure Eligible comes before Partially Eligible and Not Eligible
        rank = {"Eligible": 0, "Partially Eligible": 1, "Not Eligible": 2}
        ranks = [rank[r["status"]] for r in all_results]
        self.assertEqual(ranks, sorted(ranks))


if __name__ == "__main__":
    unittest.main()
