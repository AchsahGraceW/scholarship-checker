"""
Tests for Granular ML Eligibility Engine, Internet Scholarship Parser, and Flask Routes.
"""

import os
import sys
import unittest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import app
from database.seed_data import ALL_SCHEMES
from eligibility_engine import evaluate_scheme
from internet_scholarships import parse_scholarship_from_text
from ml_engine import FEATURE_NAMES, get_model_metadata


def get_scheme(code):
    for s in ALL_SCHEMES:
        if s["scheme_code"] == code:
            return s
    raise KeyError(f"Scheme not found: {code}")


class TestGranularMLEngine(unittest.TestCase):
    """Verify ML model metadata and minute granular criteria across SSP/NSP/AICTE."""

    def test_ml_model_trained_with_high_accuracy(self):
        meta = get_model_metadata()
        self.assertEqual(meta["num_features"], len(FEATURE_NAMES))
        self.assertGreaterEqual(meta["metrics"]["accuracy"], 0.90)
        self.assertGreaterEqual(meta["metrics"]["cv_accuracy"], 0.90)

    def test_ssp_obc_subcaste_income_slabs(self):
        ssp_obc = get_scheme("KA-SSP-OBC-POSTMATRIC")
        base = {
            "state": "Karnataka",
            "category": "OBC",
            "gender": "Female",
            "education_level": "Undergraduate",
            "percentage": 75.0,
            "admission_quota": "Government / CET Quota",
            "institution_type": "Government",
            "attendance_percentage": 85.0,
            "domicile_years": 12,
            "has_backlogs": False,
            "receiving_other_scholarship": False,
            "aadhaar_bank_seeded": True,
        }
        # Cat-1 allows up to 2.5L
        cat1_student = dict(base, sub_caste="Cat-1", annual_income=200000)
        res_cat1 = evaluate_scheme(cat1_student, ssp_obc)
        self.assertEqual(res_cat1["status"], "Eligible")

        # 2A allows only up to 1.0L, so 2.0L must fail
        cat2a_student = dict(base, sub_caste="2A", annual_income=200000)
        res_2a = evaluate_scheme(cat2a_student, ssp_obc)
        self.assertNotEqual(res_2a["status"], "Eligible")
        self.assertTrue(any("100,000" in msg for msg in res_2a["failed_criteria"]))

    def test_ssp_management_quota_rejected(self):
        ssp_obc = get_scheme("KA-SSP-OBC-POSTMATRIC")
        mgmt_student = {
            "state": "Karnataka",
            "category": "OBC",
            "sub_caste": "2A",
            "education_level": "Undergraduate",
            "percentage": 80.0,
            "annual_income": 80000,
            "admission_quota": "Management / NRI Quota",
            "attendance_percentage": 90.0,
        }
        res = evaluate_scheme(mgmt_student, ssp_obc)
        self.assertNotEqual(res["status"], "Eligible")
        self.assertTrue(any("Government/CET quota" in msg for msg in res["failed_criteria"]))

    def test_vidyasiri_requires_hosteller(self):
        vidyasiri = get_scheme("KA-SSP-VIDYASIRI")
        day_scholar = {
            "state": "Karnataka",
            "category": "OBC",
            "sub_caste": "2A",
            "education_level": "Undergraduate",
            "percentage": 72.0,
            "annual_income": 85000,
            "hostel_status": "Day Scholar",
            "attendance_percentage": 82.0,
        }
        res = evaluate_scheme(day_scholar, vidyasiri)
        self.assertTrue(any("Hosteller" in msg for msg in res["failed_criteria"]))

    def test_saksham_disability_threshold(self):
        saksham = get_scheme("AICTE-SAKSHAM-DISABILITY")
        student = {
            "state": "Karnataka",
            "category": "General",
            "education_level": "Undergraduate",
            "course_stream": "B.E. Computer Science",
            "percentage": 70.0,
            "annual_income": 300000,
            "disability_status": True,
            "disability_percentage": 50,
        }
        res = evaluate_scheme(student, saksham)
        self.assertEqual(res["status"], "Eligible")

    def test_raitha_vidya_nidhi_farmer_child(self):
        raitha = get_scheme("KA-RAITHA-VIDYA-NIDHI")
        farmer_child = {
            "state": "Karnataka",
            "category": "General",
            "education_level": "Undergraduate",
            "percentage": 65.0,
            "annual_income": 300000,
            "special_ward": "Farmer Child",
            "domicile_years": 10,
        }
        res = evaluate_scheme(farmer_child, raitha)
        self.assertEqual(res["status"], "Eligible")


class TestInternetDiscoveryAndRoutes(unittest.TestCase):
    """Verify web scholarship parser and Flask endpoints."""

    def test_parse_scholarship_from_text(self):
        scheme = parse_scholarship_from_text(
            title="Karnataka SSP Engineering Scholarship for OBC Girls",
            snippet="Available for Karnataka UG engineering girl students with 60% marks and family income up to Rs 2.5 lakh.",
            url="https://ssp.postmatric.karnataka.gov.in/test",
        )
        self.assertEqual(scheme.eligible_states, "Karnataka")
        self.assertEqual(scheme.eligible_gender, "Female")
        self.assertEqual(scheme.max_annual_income, 250000.0)
        self.assertEqual(scheme.min_percentage, 60.0)
        self.assertIn("OBC", scheme.eligible_categories)

    def test_flask_routes_smoke(self):
        client = app.test_client()
        for path in ["/", "/scholarships", "/discover", "/eligibility", "/api/schemes", "/api/ml-status", "/health"]:
            resp = client.get(path)
            self.assertEqual(resp.status_code, 200, f"Route {path} returned {resp.status_code}")

        post_resp = client.post(
            "/eligibility",
            data={
                "student_name": "Test Student",
                "age": "20",
                "gender": "Female",
                "education_level": "Undergraduate",
                "course_stream": "B.E. ISE",
                "percentage": "82",
                "annual_income": "90000",
                "category": "OBC",
                "sub_caste": "2A",
                "state": "Karnataka",
                "area_type": "Rural",
                "admission_quota": "Government / CET Quota",
                "attendance_percentage": "85",
            },
        )
        self.assertEqual(post_resp.status_code, 200)
        self.assertIn(b"ML Confidence", post_resp.data)


if __name__ == "__main__":
    unittest.main()
