"""
Seed Script for ScholarConnect (Complete Project).

Creates MySQL tables via SQLAlchemy and inserts:
  - 8 demonstration scholarship & government scheme records (is_demo_data=True)
  - 1 demo student account with a real hashed password
  - 1 demo admin account with a real hashed password
  - Initial rule-engine eligibility results for the demo student

DEMO ACCOUNTS (Change passwords before any public deployment):
  Student : student.demo@scholarconnect.edu.in  /  Student@123
  Admin   : admin@scholarconnect.edu.in         /  Admin@123

IMPORTANT:
All scholarship figures, deadlines, and cutoffs in this file are
DEMONSTRATION DATA ONLY. Verify official values on NSP / SSP / UMANG.
"""

from datetime import date
import os
import sys

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from database.scholarships_catalog import CATALOG_SCHEMES

DEMO_SCHEMES = [
    {
        "scheme_code": "DEMO-NSP-CSSS",
        "scheme_name": "Central Sector Merit Scholarship (Demo)",
        "provider_name": "Central Government – NSP Reference",
        "scheme_type": "Central Scholarship",
        "short_description": (
            "Demonstration entry representing a central merit-cum-need scholarship "
            "for students pursuing undergraduate or postgraduate studies across India."
        ),
        "full_description": (
            "This demonstration record illustrates how central higher-education "
            "scholarships are structured in ScholarConnect. Real eligibility rules, "
            "award amounts, and application schedules must be verified on the "
            "National Scholarship Portal (NSP) before applying."
        ),
        "benefits_summary": "Up to ₹12,000–₹20,000 / year (Demo figure)",
        "benefits_details": (
            "Annual financial assistance disbursed via Direct Benefit Transfer (DBT) "
            "to support tuition and study expenses. Actual amounts depend on the "
            "official notification for the academic year."
        ),
        "eligibility_summary": "UG/PG students • Income ≤ ₹4.5L • Min 80% marks (Demo)",
        "eligibility_criteria": "\n".join([
            "Must be an Indian citizen enrolled in a recognized Undergraduate or Postgraduate programme (Demo).",
            "Annual family income should not exceed ₹4,50,000 (Demo threshold).",
            "Minimum 80% aggregate marks in Class 12 / qualifying examination (Demo).",
            "Applicable across all states and categories (Demo).",
        ]),
        "max_annual_income": 450000,
        "min_percentage": 80.00,
        "eligible_categories": "General, OBC, SC, ST, EWS, Minority",
        "eligible_states": "All India",
        "eligible_education_levels": "Undergraduate, Postgraduate",
        "eligible_gender": "All",
        "requires_rural": False,
        "requires_first_graduate": False,
        "required_documents": "\n".join([
            "Aadhaar Card (for identity verification)",
            "Class 10 and Class 12 / previous semester marks cards",
            "Valid Family Income Certificate",
            "Bonafide / College Admission Certificate",
            "Bank Passbook copy (Aadhaar-seeded for DBT)",
            "Passport-size photograph",
        ]),
        "application_process": "\n".join([
            "Check the latest notification on the official National Scholarship Portal.",
            "Complete One-Time Registration (OTR) using Aadhaar / basic details.",
            "Fill in academic, family income, and institution information accurately.",
            "Upload clear scanned copies of all required documents.",
            "Submit the application and note the generated Application ID for institute verification.",
        ]),
        "application_deadline": "Demo Date: 31 Oct 2026 (Verify on portal)",
        "official_url": "https://scholarships.gov.in",
        "is_demo_data": True,
        "status": "active",
    },
    {
        "scheme_code": "DEMO-KA-SSP",
        "scheme_name": "Karnataka Post-Matric Scholarship – SSP (Demo)",
        "provider_name": "Government of Karnataka – SSP Reference",
        "scheme_type": "State Scholarship",
        "short_description": (
            "Demonstration entry modelling a Karnataka state post-matric scholarship "
            "for PUC, diploma, degree, and engineering students."
        ),
        "full_description": (
            "Inspired by the Karnataka State Scholarship Portal (SSP) referenced in "
            "the project synopsis, this demonstration record helps showcase state-level "
            "eligibility filtering for Karnataka students. Final guidelines must be "
            "verified on the official SSP website."
        ),
        "benefits_summary": "Tuition fee support + maintenance allowance (Demo)",
        "benefits_details": (
            "Illustrative benefit covering partial/full fee reimbursement and monthly "
            "maintenance assistance credited through DBT. Verify exact rates by course "
            "and department on the official SSP portal."
        ),
        "eligibility_summary": "Karnataka domicile • Income ≤ ₹2.5L • PUC/UG/PG (Demo)",
        "eligibility_criteria": "\n".join([
            "Student must be a domicile of Karnataka studying in a recognized institution (Demo).",
            "Applicable for SC, ST, OBC, or Minority categories as per department guidelines (Demo).",
            "Annual family income limit of ₹2,50,000 for sample demonstration.",
            "Must have passed the previous qualifying examination with at least 50% (Demo).",
        ]),
        "max_annual_income": 250000,
        "min_percentage": 50.00,
        "eligible_categories": "SC, ST, OBC, Minority",
        "eligible_states": "Karnataka",
        "eligible_education_levels": "Post-Matric / PUC, Diploma, Undergraduate, Postgraduate",
        "eligible_gender": "All",
        "requires_rural": False,
        "requires_first_graduate": False,
        "required_documents": "\n".join([
            "Student Aadhaar Card",
            "Caste & Income Certificate (with RD number)",
            "SSLC / PUC / Previous Year Marks Card",
            "College Admission Fee Receipt",
            "Aadhaar-linked Bank Account details",
            "Hostel Certificate (if applicable)",
        ]),
        "application_process": "\n".join([
            "Visit the official Karnataka State Scholarship Portal (SSP).",
            "Create a student account using Aadhaar authentication.",
            "Link SATS / University Registration Number and e-attestation documents.",
            "Select the relevant department scheme and enter RD numbers for certificates.",
            "Review details, submit the form, and download the acknowledgement slip.",
        ]),
        "application_deadline": "Demo Date: 30 Nov 2026 (Verify on portal)",
        "official_url": "https://ssp.postmatric.karnataka.gov.in",
        "is_demo_data": True,
        "status": "active",
    },
    {
        "scheme_code": "DEMO-AICTE-GIRLS",
        "scheme_name": "Technical Education Support for Girl Students (Demo)",
        "provider_name": "Central Technical Education Body (Demo)",
        "scheme_type": "Central Scholarship",
        "short_description": (
            "Demonstration entry highlighting scholarships designed to encourage "
            "female students pursuing diploma and engineering degree programmes."
        ),
        "full_description": (
            "This sample record illustrates gender- and course-specific eligibility "
            "criteria stored in the ScholarConnect database. Please consult the "
            "official National Scholarship Portal for verified scheme guidelines."
        ),
        "benefits_summary": "Up to ₹50,000 / year assistance (Demo figure)",
        "benefits_details": (
            "Sample annual financial support intended for tuition fees, books, laptop, "
            "and academic project expenses. Exact disbursement is subject to official "
            "government verification."
        ),
        "eligibility_summary": "Female students • Diploma/UG Tech • Income ≤ ₹8L (Demo)",
        "eligibility_criteria": "\n".join([
            "Open to female students admitted to Diploma or UG technical courses (Demo).",
            "Annual family income from all sources should not exceed ₹8,00,000 (Demo).",
            "Minimum 60% marks in the qualifying examination (Demo).",
            "Applicable across all Indian states (Demo).",
        ]),
        "max_annual_income": 800000,
        "min_percentage": 60.00,
        "eligible_categories": "General, OBC, SC, ST, EWS, Minority",
        "eligible_states": "All India",
        "eligible_education_levels": "Diploma, Undergraduate",
        "eligible_gender": "Female",
        "requires_rural": False,
        "requires_first_graduate": False,
        "required_documents": "\n".join([
            "Class 10 and Class 12 / ITI Marks Sheets",
            "Family Income Certificate issued by competent authority",
            "Admission Letter / Bonafide Certificate from college",
            "Tuition Fee Receipt for current academic year",
            "Bank Account Passbook (student name)",
            "Aadhaar Card and passport-size photo",
        ]),
        "application_process": "\n".join([
            "Register on the National Scholarship Portal (NSP).",
            "Select the technical education scheme for female students under Central Schemes.",
            "Enter institution, course, and family income details.",
            "Upload all supporting PDF documents within the specified size limits.",
            "Submit and follow up with your college nodal officer for verification.",
        ]),
        "application_deadline": "Demo Date: 15 Nov 2026 (Verify on portal)",
        "official_url": "https://scholarships.gov.in",
        "is_demo_data": True,
        "status": "active",
    },
    {
        "scheme_code": "DEMO-KA-HOSTEL",
        "scheme_name": "Vidyasiri Food & Accommodation Scheme (Demo)",
        "provider_name": "Government of Karnataka – Welfare Dept. (Demo)",
        "scheme_type": "Welfare Scheme",
        "short_description": (
            "Demonstration entry for state welfare support assisting post-matric "
            "students who do not have access to government hostels."
        ),
        "full_description": (
            "This sample record shows how non-tuition welfare schemes (such as food "
            "and hostel stipends) fit alongside academic scholarships inside the "
            "ScholarConnect platform. Verify current rules on Karnataka SSP."
        ),
        "benefits_summary": "₹1,500 / month for 10 months (Demo figure)",
        "benefits_details": (
            "Illustrative monthly stipend towards food and accommodation expenses "
            "credited directly to the student's bank account via DBT."
        ),
        "eligibility_summary": "Karnataka • Non-hosteller • Income ≤ ₹2.5L (Demo)",
        "eligibility_criteria": "\n".join([
            "Resident of Karnataka pursuing Post-Matric / UG / PG studies (Demo).",
            "Student should not already be residing in a government-run hostel (Demo).",
            "Annual family income up to ₹2,50,000 (Demo).",
            "Applies to eligible reserved and EWS categories (Demo).",
        ]),
        "max_annual_income": 250000,
        "min_percentage": 50.00,
        "eligible_categories": "OBC, SC, ST, EWS, Minority",
        "eligible_states": "Karnataka",
        "eligible_education_levels": "Post-Matric / PUC, Diploma, Undergraduate, Postgraduate",
        "eligible_gender": "All",
        "requires_rural": False,
        "requires_first_graduate": False,
        "required_documents": "\n".join([
            "Aadhaar Card and Residence Proof",
            "Income and Caste Certificate",
            "College Study Certificate & Previous Marks Card",
            "Self-declaration for non-government hostel stay",
            "Aadhaar-seeded Bank Passbook",
        ]),
        "application_process": "\n".join([
            "Log in to the official Karnataka SSP portal.",
            "Choose the Food and Accommodation Assistance option during submission.",
            "Provide college location and current residential address details.",
            "Attach supporting certificates and submit before the announced deadline.",
        ]),
        "application_deadline": "Demo Date: 31 Dec 2026 (Verify on portal)",
        "official_url": "https://ssp.postmatric.karnataka.gov.in",
        "is_demo_data": True,
        "status": "active",
    },
    {
        "scheme_code": "DEMO-NSP-MINORITY",
        "scheme_name": "Post-Matric Minority Student Scholarship (Demo)",
        "provider_name": "Central Government – NSP Reference",
        "scheme_type": "Central Scholarship",
        "short_description": (
            "Demonstration entry modelling financial assistance for meritorious "
            "students belonging to minority communities across India."
        ),
        "full_description": (
            "Created for demonstration. Actual scheme status, quota, and eligibility "
            "terms must always be checked on the official National Scholarship Portal."
        ),
        "benefits_summary": "Admission + tuition fee support & allowance (Demo)",
        "benefits_details": (
            "Sample assistance covering academic fees and maintenance allowance "
            "depending on day-scholar or hosteller status."
        ),
        "eligibility_summary": "Minority category • Income ≤ ₹2L • Min 50% (Demo)",
        "eligibility_criteria": "\n".join([
            "Student belongs to a notified minority community (Demo).",
            "Minimum 50% marks in the previous final examination (Demo).",
            "Annual family income does not exceed ₹2,00,000 (Demo).",
            "Enrolled in Class 11 to PhD level in a recognized institution (Demo).",
        ]),
        "max_annual_income": 200000,
        "min_percentage": 50.00,
        "eligible_categories": "Minority",
        "eligible_states": "All India",
        "eligible_education_levels": "Post-Matric / PUC, Diploma, Undergraduate, Postgraduate, PhD",
        "eligible_gender": "All",
        "requires_rural": False,
        "requires_first_graduate": False,
        "required_documents": "\n".join([
            "Student Aadhaar Card",
            "Self-declared Community Certificate",
            "Family Income Certificate",
            "Previous Academic Marks Sheet",
            "Institution Verification Form",
            "Bank Passbook Copy",
        ]),
        "application_process": "\n".join([
            "Open the National Scholarship Portal (NSP) or UMANG app.",
            "Complete registration and select the Post-Matric Minority scheme.",
            "Enter academic marks, income, and bank details.",
            "Upload required certificates and complete final submission.",
        ]),
        "application_deadline": "Demo Date: 31 Oct 2026 (Verify on portal)",
        "official_url": "https://scholarships.gov.in",
        "is_demo_data": True,
        "status": "active",
    },
    {
        "scheme_code": "DEMO-MERIT-NMMSS",
        "scheme_name": "Merit-cum-Means Higher Education Grant (Demo)",
        "provider_name": "Central Government – Merit Pool (Demo)",
        "scheme_type": "Merit Scholarship",
        "short_description": (
            "Demonstration entry for high-achieving students from economically "
            "weaker backgrounds pursuing professional and science degrees."
        ),
        "full_description": (
            "Shows how merit cutoffs combine with family income ceilings in the "
            "rule-based eligibility engine."
        ),
        "benefits_summary": "Up to ₹25,000 / year merit grant (Demo figure)",
        "benefits_details": (
            "Illustrative renewable annual grant for students maintaining strong "
            "academic standing each year."
        ),
        "eligibility_summary": "Min 75% marks • Income ≤ ₹3.5L • UG/PG (Demo)",
        "eligibility_criteria": "\n".join([
            "Minimum 75% aggregate in Class 12 or previous degree examination (Demo).",
            "Annual family income must be ₹3,50,000 or below (Demo).",
            "Open to students enrolled in professional, science, or engineering courses (Demo).",
            "Available to students across India (Demo).",
        ]),
        "max_annual_income": 350000,
        "min_percentage": 75.00,
        "eligible_categories": "General, OBC, SC, ST, EWS, Minority",
        "eligible_states": "All India",
        "eligible_education_levels": "Undergraduate, Postgraduate",
        "eligible_gender": "All",
        "requires_rural": False,
        "requires_first_graduate": False,
        "required_documents": "\n".join([
            "Academic Marks Cards (SSLC, PUC / Degree)",
            "Valid Family Income Certificate",
            "Institution Bonafide Certificate",
            "Fee Structure / Receipt",
            "Bank Passbook Copy",
        ]),
        "application_process": "\n".join([
            "Verify scheme eligibility on the official NSP portal.",
            "Register and authenticate with your Aadhaar-linked mobile number.",
            "Provide course details, scores, and income certificate number.",
            "Upload supporting documents and track institute approval online.",
        ]),
        "application_deadline": "Demo Date: 20 Nov 2026 (Verify on portal)",
        "official_url": "https://scholarships.gov.in",
        "is_demo_data": True,
        "status": "active",
    },
    {
        "scheme_code": "DEMO-UMANG-DIGITAL",
        "scheme_name": "Digital Learning & Skill Development Aid (Demo)",
        "provider_name": "Digital India / UMANG Reference (Demo)",
        "scheme_type": "Welfare Scheme",
        "short_description": (
            "Demonstration entry representing digital literacy, certification, "
            "and skill-development support available via national citizen portals."
        ),
        "full_description": (
            "Highlights non-cash and subsidy-based government welfare programmes "
            "accessible through Digital India and UMANG services."
        ),
        "benefits_summary": "Certification fee waiver & stipend (Demo figure)",
        "benefits_details": (
            "Sample support offering subsidized skill courses, digital learning "
            "resources, and completion incentives."
        ),
        "eligibility_summary": "UG/PG/Diploma • All categories • Income ≤ ₹6L (Demo)",
        "eligibility_criteria": "\n".join([
            "Students pursuing Diploma, Undergraduate, or Postgraduate courses (Demo).",
            "Annual family income up to ₹6,00,000 (Demo).",
            "Open to students from both rural and urban areas across India (Demo).",
        ]),
        "max_annual_income": 600000,
        "min_percentage": 45.00,
        "eligible_categories": "General, OBC, SC, ST, EWS, Minority",
        "eligible_states": "All India",
        "eligible_education_levels": "Diploma, Undergraduate, Postgraduate",
        "eligible_gender": "All",
        "requires_rural": False,
        "requires_first_graduate": False,
        "required_documents": "\n".join([
            "Aadhaar Card / Government ID",
            "Student College ID Card",
            "Income Self-declaration or Certificate",
            "Bank Details for DBT (if stipend applies)",
        ]),
        "application_process": "\n".join([
            "Access the UMANG web portal or Digital India services directory.",
            "Search for Education & Skill Development schemes.",
            "Complete the online enrolment form with student verification details.",
            "Track application status inside the portal dashboard.",
        ]),
        "application_deadline": "Demo Date: Rolling / Open (Verify on portal)",
        "official_url": "https://web.umang.gov.in",
        "is_demo_data": True,
        "status": "active",
    },
    {
        "scheme_code": "DEMO-KA-RURAL",
        "scheme_name": "Rural First-Graduate Higher Education Aid (Demo)",
        "provider_name": "State Higher Education Dept. (Demo)",
        "scheme_type": "State Scholarship",
        "short_description": (
            "Demonstration entry supporting first-generation college students from "
            "rural backgrounds continuing higher education."
        ),
        "full_description": (
            "Directly reflects the project's social impact objective of supporting "
            "rural and economically weaker students. All parameters are unverified "
            "sample placeholders."
        ),
        "benefits_summary": "Up to ₹15,000 / year book & fee aid (Demo figure)",
        "benefits_details": (
            "Illustrative annual grant covering college registration, books, and "
            "academic material for rural first-generation learners."
        ),
        "eligibility_summary": "Karnataka rural • First graduate • Income ≤ ₹3L (Demo)",
        "eligibility_criteria": "\n".join([
            "Student resides in a rural area of Karnataka (Demo).",
            "First graduate in the immediate family pursuing UG / Diploma (Demo).",
            "Annual family income does not exceed ₹3,00,000 (Demo).",
            "Minimum 55% in the previous qualifying exam (Demo).",
        ]),
        "max_annual_income": 300000,
        "min_percentage": 55.00,
        "eligible_categories": "General, OBC, SC, ST, EWS, Minority",
        "eligible_states": "Karnataka",
        "eligible_education_levels": "Diploma, Undergraduate",
        "eligible_gender": "All",
        "requires_rural": True,
        "requires_first_graduate": True,
        "required_documents": "\n".join([
            "Rural Study Certificate (10 years / applicable period)",
            "Family Income Certificate",
            "First-Graduate Declaration Affidavit",
            "College Admission Confirmation & Fee Receipt",
            "Aadhaar Card and Bank Passbook",
        ]),
        "application_process": "\n".join([
            "Visit the official Digital India / State Scholarship portal.",
            "Upload rural study proof and first-graduate declaration.",
            "Enter current institution and course information.",
            "Submit application and retain the reference slip.",
        ]),
        "application_deadline": "Demo Date: 15 Dec 2026 (Verify on portal)",
        "official_url": "https://www.digitalindia.gov.in",
        "is_demo_data": True,
        "status": "active",
    },
]

DEMO_STUDENT = {
    "full_name": "Ananya R (Demo Student)",
    "email": "student.demo@scholarconnect.edu.in",
    "mobile_number": "9876543210",
    "password_plain": "Student@123",
    "role": "student",
    "is_demo_data": True,
    "profile": {
        "date_of_birth": date(2005, 6, 15),
        "age": 21,
        "gender": "Female",
        "category": "OBC",
        "disability_status": False,
        "state": "Karnataka",
        "district": "Bengaluru Urban",
        "area_type": "Urban",
        "education_level": "Undergraduate",
        "course_stream": "B.E. – Information Science & Engineering",
        "institution_name": "Dr. Ambedkar Institute of Technology, Bengaluru",
        "year_of_study": "2nd Year",
        "previous_percentage": 84.50,
        "annual_family_income": 220000,
        "parent_occupation": "Private Sector / Self-Employed",
        "first_graduate": True,
        "is_demo_data": True,
    },
}

DEMO_ADMIN = {
    "full_name": "ScholarConnect Admin",
    "email": "admin@scholarconnect.edu.in",
    "mobile_number": "9900000001",
    "password_plain": "Admin@123",
    "role": "admin",
    "is_demo_data": True,
}

ALL_SCHEMES = DEMO_SCHEMES + CATALOG_SCHEMES


def seed_database():
    """Create tables (if missing) and seed demo schemes, student, admin, and initial evaluations."""
    from app import app
    from eligibility_engine import evaluate_all_schemes
    from models import db, EligibilityResult, Scheme, StudentProfile, User

    with app.app_context():
        print("Creating MySQL tables via SQLAlchemy (if they do not exist)...")
        db.create_all()

        # 1. Seed demonstration + real-world catalog schemes
        inserted_schemes = 0
        all_schemes = []
        for item in ALL_SCHEMES:
            existing = Scheme.query.filter_by(scheme_code=item["scheme_code"]).first()
            if existing:
                all_schemes.append(existing)
                continue
            scheme = Scheme(**item)
            db.session.add(scheme)
            db.session.flush()
            all_schemes.append(scheme)
            inserted_schemes += 1

        # 2. Seed demo student account (with hashed password)
        demo_user = User.query.filter_by(email=DEMO_STUDENT["email"]).first()
        if not demo_user:
            demo_user = User(
                full_name=DEMO_STUDENT["full_name"],
                email=DEMO_STUDENT["email"],
                mobile_number=DEMO_STUDENT["mobile_number"],
                role=DEMO_STUDENT["role"],
                is_demo_data=True,
            )
            demo_user.set_password(DEMO_STUDENT["password_plain"])
            db.session.add(demo_user)
            db.session.flush()

            profile = StudentProfile(user_id=demo_user.id, **DEMO_STUDENT["profile"])
            db.session.add(profile)
            db.session.flush()
            print(f"Created demo student -> {demo_user.email} / {DEMO_STUDENT['password_plain']}")
        else:
            profile = demo_user.profile
            # Upgrade placeholder hash from Phase 1 if still present
            if demo_user.password_hash.startswith("PHASE1_"):
                demo_user.set_password(DEMO_STUDENT["password_plain"])
            print(f"Demo student already exists -> {demo_user.email}")

        # 3. Seed demo admin account (with hashed password)
        demo_admin = User.query.filter_by(email=DEMO_ADMIN["email"]).first()
        if not demo_admin:
            demo_admin = User(
                full_name=DEMO_ADMIN["full_name"],
                email=DEMO_ADMIN["email"],
                mobile_number=DEMO_ADMIN["mobile_number"],
                role=DEMO_ADMIN["role"],
                is_demo_data=True,
            )
            demo_admin.set_password(DEMO_ADMIN["password_plain"])
            db.session.add(demo_admin)
            db.session.flush()
            print(f"Created demo admin   -> {demo_admin.email} / {DEMO_ADMIN['password_plain']}")
        else:
            print(f"Demo admin already exists -> {demo_admin.email}")

        # 4. Run real eligibility engine once for demo student if no real results saved yet
        existing_real = EligibilityResult.query.filter_by(
            user_id=demo_user.id, is_sample_result=False
        ).count()
        if existing_real == 0 and profile:
            active_schemes = [s for s in all_schemes if s.status == "active"]
            evaluated = evaluate_all_schemes(profile, active_schemes)
            for res in evaluated:
                db.session.add(
                    EligibilityResult(
                        user_id=demo_user.id,
                        student_profile_id=profile.id,
                        scheme_id=res["scheme"].id,
                        eligibility_status=res["status"],
                        match_score=res["match_score"],
                        remarks=res["remarks"],
                        is_sample_result=False,
                    )
                )

        db.session.commit()
        print(
            f"Done! Inserted {inserted_schemes} new demo scheme(s). "
            f"Totals -> Users: {User.query.count()}, Profiles: {StudentProfile.query.count()}, "
            f"Schemes: {Scheme.query.count()}, EligibilityResults: {EligibilityResult.query.count()}"
        )


if __name__ == "__main__":
    seed_database()
