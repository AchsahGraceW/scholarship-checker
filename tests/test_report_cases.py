"""
The test cases of report Tables 6.1 (valid input) and 6.2 (invalid input),
run against the Flask app on an in-memory SQLite database.

"Scheme A" is the report's illustrative rule: Karnataka residence, annual family
income up to Rs. 2,50,000 and at least 60% marks.
"""

import os
import sys
import unittest

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

# Must be set before the app is imported, so that no real database is touched.
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from app import app  # noqa: E402
from database.seed_data import build_scheme  # noqa: E402
from models import db, User  # noqa: E402

SCHEME_A = {
    "scheme_code": "TEST-A",
    "scheme_name": "Scheme A",
    "provider_name": "Test provider",
    "scheme_type": "State Scholarship",
    "short_description": "Illustrative scheme from report section 6.1.",
    "benefits_summary": "Test benefit",
    "eligibility_summary": "Karnataka, income up to 2.5L, marks 60%+",
    "application_process": "Apply on the official portal.",
    "official_url": "https://scholarships.gov.in",
    "rules": [("state", "=", "Karnataka"), ("income", "<=", "250000"), ("marks", ">=", "60")],
    "documents": ["Income certificate", "Marks card"],
}

ACCOUNT = {
    "full_name": "Test Student",
    "email": "student.test@example.com",
    "password": "Test-Pass-1",
    "confirm_password": "Test-Pass-1",
}

DETAILS = {
    "student_name": "Test Student", "age": "20", "gender": "Female", "category": "OBC",
    "state": "Karnataka", "area_type": "Urban", "education_level": "Undergraduate",
    "course": "B.E. / B.Tech", "marks": "75", "income": "200000", "occupation": "Other",
}


class ReportTestCases(unittest.TestCase):

    def setUp(self):
        app.config["TESTING"] = True
        app.config["AUTO_INIT_DB"] = False  # only Scheme A, no seed schemes
        with app.app_context():
            db.drop_all()
            db.create_all()
            db.session.add(build_scheme(SCHEME_A))
            db.session.commit()
        self.client = app.test_client()

    def register(self, **changes):
        return self.client.post("/register", data={**ACCOUNT, **changes})

    def check_eligibility(self, **changes):
        return self.client.post("/eligibility", data={**DETAILS, **changes})

    def assert_scheme_a_shown(self, response, shown):
        """'Shown' means Scheme A is reported as Eligible."""
        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        expected, other = ("Eligible", "Not Eligible") if shown else ("Not Eligible", "Eligible")
        self.assertIn(f'result-card" data-status="{expected}"', page)
        self.assertNotIn(f'result-card" data-status="{other}"', page)

    # --- Table 6.1: valid input --------------------------------------------
    def test_v1_new_user_account_is_created(self):
        response = self.register()
        self.assertEqual(response.status_code, 302)
        with app.app_context():
            user = User.query.filter_by(email=ACCOUNT["email"]).one()
            self.assertNotEqual(user.password_hash, ACCOUNT["password"])
            self.assertIsNotNone(user.profile)

    def test_v2_correct_email_and_password_log_in(self):
        self.register()
        self.client.get("/logout")
        response = self.client.post("/login", data={"email": ACCOUNT["email"], "password": ACCOUNT["password"]})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.client.get("/dashboard").status_code, 200)

    def test_v3_matching_student_sees_scheme_a(self):
        self.assert_scheme_a_shown(self.check_eligibility(), True)

    def test_v4_boundary_values_match(self):
        self.assert_scheme_a_shown(self.check_eligibility(income="250000", marks="60"), True)

    def test_v5_official_website_link_is_offered(self):
        page = self.client.get("/schemes/1").get_data(as_text=True)
        self.assertIn('href="https://scholarships.gov.in"', page)

    # --- Table 6.2: invalid input ------------------------------------------
    def test_i1_registered_email_is_rejected(self):
        self.register()
        self.client.get("/logout")
        response = self.register()
        self.assertEqual(response.status_code, 409)

    def test_i2_wrong_password_is_denied(self):
        self.register()
        self.client.get("/logout")
        response = self.client.post("/login", data={"email": ACCOUNT["email"], "password": "wrong-password"})
        self.assertEqual(response.status_code, 401)
        self.assertEqual(self.client.get("/dashboard").status_code, 302)

    def test_i3_empty_required_field_shows_a_message(self):
        for field in ("state", "category", "course", "gender", "age", "occupation"):
            response = self.check_eligibility(**{field: ""})
            self.assertEqual(response.status_code, 400, field)
            self.assertIn("alert-danger", response.get_data(as_text=True), field)

    def test_i4_negative_income_or_marks_above_100_are_rejected(self):
        for change in ({"income": "-1"}, {"marks": "101"}, {"income": "nan"}, {"course": "Invented"}):
            self.assertEqual(self.check_eligibility(**change).status_code, 400, change)

    def test_i5_income_above_the_limit_hides_scheme_a(self):
        self.assert_scheme_a_shown(self.check_eligibility(income="400000"), False)


if __name__ == "__main__":
    unittest.main()
