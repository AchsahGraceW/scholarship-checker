"""
Machine Learning Eligibility Training & Inference Engine for ScholarConnect.

Extracts 28 granular features per (student, scheme) pair — including Karnataka SSP
sub-caste income slabs (Cat-1, 2A, 2B, 3A, 3B, SC, ST), CET/Government quota,
attendance percentage, hostel status, disability percentage, minority religion,
special wards (Farmer/Labour/Orphan), backlogs, BPL card, Aadhaar-DBT seeding,
domicile years, and course stream alignment.

Trains a scikit-learn RandomForestClassifier pipeline, evaluates accuracy/F1/CV
metrics, persists the model to models_ml/eligibility_model.joblib, and provides
explainable ML predictions with probability confidence scores.
"""

from datetime import datetime, timezone
import json
import os
import random

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import cross_val_score, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(BASE_DIR, "models_ml")
MODEL_PATH = os.path.join(MODEL_DIR, "eligibility_model.joblib")
META_PATH = os.path.join(MODEL_DIR, "model_metadata.json")
CUSTOM_DATA_PATH = os.path.join(MODEL_DIR, "custom_training_data.json")

CLASSES = ["Eligible", "Partially Eligible", "Not Eligible"]

FEATURE_NAMES = [
    "income_ratio",
    "income_within_limit",
    "income_missing",
    "marks_margin",
    "marks_within_limit",
    "marks_missing",
    "state_match",
    "state_missing",
    "category_match",
    "category_missing",
    "sub_caste_match",
    "education_match",
    "education_missing",
    "gender_match",
    "gender_missing",
    "age_in_range",
    "rural_match",
    "first_grad_match",
    "hosteller_match",
    "govt_quota_match",
    "institution_type_match",
    "attendance_margin",
    "backlog_ok",
    "disability_match",
    "religion_match",
    "special_ward_match",
    "no_double_benefit_ok",
    "stream_match",
    "hard_failures_count",
    "missing_fields_count",
    "passed_fields_count",
    "profile_completeness",
]

_MODEL_CACHE = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_attr(obj, key, default=None):
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _split_csv(value):
    if not value:
        return []
    return [part.strip().lower() for part in str(value).split(",") if part.strip()]


def _to_float(value):
    if value is None or str(value).strip() == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_bool(value, default=False):
    if isinstance(value, bool):
        return value
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().lower() in {"true", "1", "yes", "on"}


def _normalize_education(value):
    text = (value or "").strip().lower()
    if "pre-matric" in text or "school" in text or "10" in text:
        return "pre-matric"
    if "post-matric" in text or "puc" in text or "12" in text or "11" in text:
        return "post-matric / puc"
    if "diploma" in text or "iti" in text:
        return "diploma"
    if "undergraduate" in text or "b.e" in text or "b.tech" in text or "b.sc" in text or "ug" in text:
        return "undergraduate"
    if "postgraduate" in text or "m.tech" in text or "m.sc" in text or "mba" in text or "pg" in text:
        return "postgraduate"
    if "phd" in text or "research" in text or "doctorate" in text:
        return "phd"
    return text


def _get_granular_rules(scheme):
    raw = _get_attr(scheme, "granular_rules")
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str) and raw.strip():
        try:
            parsed = json.loads(raw)
            return parsed if isinstance(parsed, dict) else {}
        except (ValueError, TypeError):
            return {}
    return {}


def _get_student_extra(student_data):
    """Merge top-level dict/ORM fields with StudentProfile.extra_attributes JSON."""
    extra = {}
    if not isinstance(student_data, dict) and hasattr(student_data, "get_extra"):
        extra.update(student_data.get_extra() or {})
    raw_extra = _get_attr(student_data, "extra_attributes")
    if isinstance(raw_extra, str) and raw_extra.strip():
        try:
            parsed = json.loads(raw_extra)
            if isinstance(parsed, dict):
                extra.update(parsed)
        except (ValueError, TypeError):
            pass
    elif isinstance(raw_extra, dict):
        extra.update(raw_extra)
    return extra


def _read_student_field(student_data, extra, key, default=None):
    val = _get_attr(student_data, key, None)
    if val is not None and str(val).strip() != "":
        return val
    return extra.get(key, default)


# ---------------------------------------------------------------------------
# Granular Feature Extraction + Explainable Criteria
# ---------------------------------------------------------------------------

def extract_granular_features(student_data, scheme):
    """
    Evaluate all minute criteria for (student_data, scheme) and return:
      - feature_vector: list[float] aligned with FEATURE_NAMES
      - passed: list[str]
      - failed: list[str]
      - missing: list[str]
      - rule_score: int (0..100)
    """
    extra = _get_student_extra(student_data)
    rules = _get_granular_rules(scheme)

    passed = []
    failed = []
    missing = []
    checks = []

    # Read all student fields (core + minute)
    state = str(_read_student_field(student_data, extra, "state", "") or "").strip()
    category = str(_read_student_field(student_data, extra, "category", "") or "").strip()
    sub_caste = str(_read_student_field(student_data, extra, "sub_caste", "") or "").strip()
    gender = str(_read_student_field(student_data, extra, "gender", "") or "").strip()
    area_type = str(_read_student_field(student_data, extra, "area_type", "") or "").strip()
    education_raw = str(_read_student_field(student_data, extra, "education_level", "") or "").strip()
    education = _normalize_education(education_raw)
    course_stream = str(_read_student_field(student_data, extra, "course_stream", "") or "").strip()

    income = _to_float(_read_student_field(student_data, extra, "annual_income"))
    if income is None:
        income = _to_float(_read_student_field(student_data, extra, "annual_family_income"))

    percentage = _to_float(_read_student_field(student_data, extra, "percentage"))
    if percentage is None:
        percentage = _to_float(_read_student_field(student_data, extra, "previous_percentage"))

    age = _to_float(_read_student_field(student_data, extra, "age"))
    first_graduate = _to_bool(_read_student_field(student_data, extra, "first_graduate"), default=False)
    first_grad_raw = _read_student_field(student_data, extra, "first_graduate")

    hostel_status = str(_read_student_field(student_data, extra, "hostel_status", "") or "").strip()
    institution_type = str(_read_student_field(student_data, extra, "institution_type", "") or "").strip()
    admission_quota = str(_read_student_field(student_data, extra, "admission_quota", "") or "").strip()
    attendance_pct = _to_float(_read_student_field(student_data, extra, "attendance_percentage"))
    has_backlogs = _read_student_field(student_data, extra, "has_backlogs")
    disability_status = _to_bool(_read_student_field(student_data, extra, "disability_status"), default=False)
    disability_pct = _to_float(_read_student_field(student_data, extra, "disability_percentage"))
    minority_religion = str(_read_student_field(student_data, extra, "minority_religion", "") or "").strip()
    special_ward = str(_read_student_field(student_data, extra, "special_ward", "") or "").strip()
    receiving_other = _read_student_field(student_data, extra, "receiving_other_scholarship")
    aadhaar_seeded = _read_student_field(student_data, extra, "aadhaar_bank_seeded")
    domicile_years = _to_float(_read_student_field(student_data, extra, "domicile_years"))

    # Effective caste label (prefer sub_caste if provided, else category)
    effective_caste = sub_caste or category

    # 1. State / Domicile check (weight 18)
    eligible_states = _split_csv(_get_attr(scheme, "eligible_states"))
    state_match = 1.0
    state_missing = 0.0
    if not eligible_states or "all india" in eligible_states or "all" in eligible_states:
        passed.append("Open to students across all Indian states.")
        checks.append((18, True))
    elif not state:
        missing.append("Domicile state not provided.")
        state_match = 0.0
        state_missing = 1.0
        checks.append((18, None))
    elif state.lower() in eligible_states:
        passed.append(f"Domicile state matches ({state}).")
        checks.append((18, True))
    else:
        failed.append(f"Requires domicile in {_get_attr(scheme, 'eligible_states')} (you entered {state}).")
        state_match = 0.0
        checks.append((18, False))

    # 2. Income check — including category/sub-caste specific slabs (weight 22)
    max_income = _to_float(_get_attr(scheme, "max_annual_income"))
    slab_map = rules.get("income_limits_by_caste") or {}
    if slab_map and effective_caste:
        for k, v in slab_map.items():
            if k.lower() == effective_caste.lower():
                max_income = float(v)
                break

    income_ratio = 0.5
    income_within = 1.0
    income_missing = 0.0
    if max_income is None or max_income <= 0:
        passed.append("No strict income ceiling specified.")
        income_ratio = 0.0
        checks.append((22, True))
    elif income is None:
        missing.append("Annual family income not provided.")
        income_within = 0.0
        income_missing = 1.0
        income_ratio = 1.0
        checks.append((22, None))
    else:
        income_ratio = min(income / max_income, 3.0)
        if income <= max_income:
            slab_note = f" for {effective_caste}" if slab_map and effective_caste else ""
            passed.append(f"Annual income ₹{income:,.0f} is within limit{slab_note} (≤ ₹{max_income:,.0f}).")
            checks.append((22, True))
        else:
            slab_note = f" for {effective_caste}" if slab_map and effective_caste else ""
            failed.append(f"Annual income ₹{income:,.0f} exceeds limit{slab_note} (≤ ₹{max_income:,.0f}).")
            income_within = 0.0
            checks.append((22, False))

    # 3. Academic Marks Percentage check (weight 18)
    min_pct = _to_float(_get_attr(scheme, "min_percentage"))
    marks_margin = 10.0
    marks_within = 1.0
    marks_missing = 0.0
    if min_pct is None or min_pct <= 0:
        passed.append("No minimum marks cutoff specified.")
        checks.append((18, True))
    elif percentage is None:
        missing.append("Previous exam percentage not provided.")
        marks_margin = 0.0
        marks_within = 0.0
        marks_missing = 1.0
        checks.append((18, None))
    else:
        marks_margin = percentage - min_pct
        if percentage >= min_pct:
            passed.append(f"Academic score {percentage:g}% meets minimum ({min_pct:g}%).")
            checks.append((18, True))
        else:
            failed.append(f"Academic score {percentage:g}% is below minimum ({min_pct:g}%).")
            marks_within = 0.0
            checks.append((18, False))

    # 4. Education Level check (weight 12)
    eligible_edu_raw = _get_attr(scheme, "eligible_education_levels")
    eligible_edu = [_normalize_education(e) for e in _split_csv(eligible_edu_raw)]
    edu_match = 1.0
    edu_missing = 0.0
    if not eligible_edu:
        passed.append("Applicable across multiple education levels.")
        checks.append((12, True))
    elif not education:
        missing.append("Education level not provided.")
        edu_match = 0.0
        edu_missing = 1.0
        checks.append((12, None))
    elif education in eligible_edu:
        passed.append(f"Education level matches ({education_raw}).")
        checks.append((12, True))
    else:
        failed.append(f"Requires {eligible_edu_raw} (you entered {education_raw}).")
        edu_match = 0.0
        checks.append((12, False))

    # 5. Category & Sub-Caste check (weight 10)
    eligible_cats = _split_csv(_get_attr(scheme, "eligible_categories"))
    allowed_sub_castes = [c.lower() for c in (rules.get("allowed_sub_castes") or [])]
    cat_match = 1.0
    cat_missing = 0.0
    sub_caste_match = 1.0
    obc_subcastes = {"cat-1", "2a", "2b", "3a", "3b", "obc"}

    if not eligible_cats or "all" in eligible_cats or "all categories" in eligible_cats:
        passed.append("Open to all categories.")
        checks.append((10, True))
    elif not category and not sub_caste:
        missing.append("Social category / sub-caste not provided.")
        cat_match = 0.0
        sub_caste_match = 0.0
        cat_missing = 1.0
        checks.append((10, None))
    else:
        cat_l = category.lower()
        sub_l = sub_caste.lower()
        matched_cat = (
            cat_l in eligible_cats
            or sub_l in eligible_cats
            or (cat_l in obc_subcastes and "obc" in eligible_cats)
            or (sub_l in obc_subcastes and "obc" in eligible_cats)
        )
        if allowed_sub_castes:
            matched_sub = (sub_l in allowed_sub_castes) or (cat_l in allowed_sub_castes)
            if not matched_sub:
                sub_caste_match = 0.0
        if matched_cat and sub_caste_match == 1.0:
            passed.append(f"Category/Caste matches ({effective_caste}).")
            checks.append((10, True))
        else:
            allowed_label = _get_attr(scheme, "eligible_categories")
            failed.append(f"Open to {allowed_label} (you entered {effective_caste}).")
            cat_match = 0.0
            checks.append((10, False))

    # 6. Gender check (weight 8)
    eligible_gender = str(_get_attr(scheme, "eligible_gender", "All") or "All").strip()
    gender_match = 1.0
    gender_missing = 0.0
    if eligible_gender.lower() in {"all", "any", ""}:
        passed.append("Open to all genders.")
        checks.append((8, True))
    elif not gender:
        missing.append("Gender not provided.")
        gender_match = 0.0
        gender_missing = 1.0
        checks.append((8, None))
    elif gender.lower() == eligible_gender.lower():
        passed.append(f"Gender criteria matches ({gender}).")
        checks.append((8, True))
    else:
        failed.append(f"Restricted to {eligible_gender} students (you entered {gender}).")
        gender_match = 0.0
        checks.append((8, False))

    # 7. Rural & First-Graduate checks
    rural_match = 1.0
    if _to_bool(_get_attr(scheme, "requires_rural", False)):
        if not area_type:
            missing.append("Area type (Rural/Urban) required to confirm this scheme.")
            rural_match = 0.5
            checks.append((8, None))
        elif area_type.lower() == "rural":
            passed.append("Rural residency condition met.")
            checks.append((8, True))
        else:
            failed.append("Requires Rural background (you entered Urban).")
            rural_match = 0.0
            checks.append((8, False))

    first_grad_match = 1.0
    if _to_bool(_get_attr(scheme, "requires_first_graduate", False)):
        if first_graduate:
            passed.append("First-generation graduate condition met.")
            checks.append((8, True))
        elif first_grad_raw is None:
            missing.append("First-graduate status needs confirmation.")
            first_grad_match = 0.5
            checks.append((8, None))
        else:
            failed.append("Requires being a first-generation college graduate.")
            first_grad_match = 0.0
            checks.append((8, False))

    # 8. Granular Minute Rules (Age, Hostel, Quota, Institution, Attendance, Backlogs, Disability, Religion, Special Ward, Double Benefit)
    age_in_range = 1.0
    min_age = rules.get("min_age")
    max_age = rules.get("max_age")
    if min_age is not None or max_age is not None:
        if age is None:
            missing.append("Age required to verify age limit.")
            age_in_range = 0.5
            checks.append((5, None))
        else:
            ok_min = True if min_age is None else age >= float(min_age)
            ok_max = True if max_age is None else age <= float(max_age)
            if ok_min and ok_max:
                passed.append(f"Age ({int(age)}) is within permitted range.")
                checks.append((5, True))
            else:
                failed.append(f"Age {int(age)} outside permitted range ({min_age or 0}–{max_age or 'any'}).")
                age_in_range = 0.0
                checks.append((5, False))

    hosteller_match = 1.0
    if rules.get("requires_hosteller"):
        if not hostel_status:
            missing.append("Hostel / Day Scholar status required (e.g., Vidyasiri requires non-local Hosteller).")
            hosteller_match = 0.5
            checks.append((8, None))
        elif "hostel" in hostel_status.lower() or "pg" in hostel_status.lower():
            passed.append(f"Hosteller / PG accommodation condition met ({hostel_status}).")
            checks.append((8, True))
        else:
            failed.append("Requires Hosteller / non-local PG stay (you selected Day Scholar).")
            hosteller_match = 0.0
            checks.append((8, False))

    govt_quota_match = 1.0
    if rules.get("requires_govt_quota"):
        if not admission_quota:
            missing.append("Admission quota (CET/Govt vs Management) needed for SSP verification.")
            govt_quota_match = 0.5
            checks.append((8, None))
        elif "govt" in admission_quota.lower() or "government" in admission_quota.lower() or "cet" in admission_quota.lower() or "merit" in admission_quota.lower():
            passed.append(f"Admission quota eligible ({admission_quota}).")
            checks.append((8, True))
        else:
            failed.append(f"SSP/State fee reimbursement excludes {admission_quota}; requires Government/CET quota.")
            govt_quota_match = 0.0
            checks.append((8, False))

    institution_type_match = 1.0
    allowed_inst = [x.lower() for x in (rules.get("allowed_institution_types") or [])]
    if allowed_inst:
        if not institution_type:
            missing.append("Institution type (Government/Aided/Private) recommended for verification.")
            institution_type_match = 0.5
            checks.append((5, None))
        elif any(a in institution_type.lower() for a in allowed_inst):
            passed.append(f"Institution type eligible ({institution_type}).")
            checks.append((5, True))
        else:
            failed.append(f"Requires {'/'.join(rules['allowed_institution_types'])} institution (entered {institution_type}).")
            institution_type_match = 0.0
            checks.append((5, False))

    attendance_margin = 10.0
    min_att = rules.get("min_attendance")
    if min_att is not None:
        if attendance_pct is None:
            missing.append(f"Attendance % not provided (scheme requires ≥ {min_att}%).")
            attendance_margin = 0.0
            checks.append((6, None))
        else:
            attendance_margin = attendance_pct - float(min_att)
            if attendance_pct >= float(min_att):
                passed.append(f"Attendance {attendance_pct:g}% meets minimum ({min_att}%).")
                checks.append((6, True))
            else:
                failed.append(f"Attendance {attendance_pct:g}% is below required {min_att}%.")
                checks.append((6, False))

    backlog_ok = 1.0
    if rules.get("max_backlogs") == 0 and has_backlogs is not None:
        if _to_bool(has_backlogs):
            failed.append("Scheme requires zero active backlogs / failed subjects.")
            backlog_ok = 0.0
            checks.append((5, False))
        else:
            passed.append("Zero active backlogs condition met.")
            checks.append((5, True))

    disability_match = 1.0
    if rules.get("requires_disability"):
        min_dpct = float(rules.get("min_disability_pct", 40))
        if not disability_status:
            failed.append(f"Requires benchmark disability (≥ {min_dpct:g}%).")
            disability_match = 0.0
            checks.append((15, False))
        elif disability_pct is None:
            missing.append(f"Disability percentage not provided (must be ≥ {min_dpct:g}%).")
            disability_match = 0.5
            checks.append((15, None))
        elif disability_pct >= min_dpct:
            passed.append(f"Disability percentage ({disability_pct:g}%) meets ≥ {min_dpct:g}% requirement.")
            checks.append((15, True))
        else:
            failed.append(f"Disability percentage {disability_pct:g}% is below required {min_dpct:g}%.")
            disability_match = 0.0
            checks.append((15, False))

    religion_match = 1.0
    allowed_religions = [r.lower() for r in (rules.get("allowed_religions") or [])]
    if allowed_religions:
        if not minority_religion or minority_religion.lower() == "none":
            if category.lower() == "minority":
                missing.append("Specify exact minority religion (Muslim, Christian, Sikh, Buddhist, Jain, Parsi).")
                religion_match = 0.5
                checks.append((10, None))
            else:
                failed.append("Restricted to notified minority communities.")
                religion_match = 0.0
                checks.append((10, False))
        elif minority_religion.lower() in allowed_religions:
            passed.append(f"Minority community matches ({minority_religion}).")
            checks.append((10, True))
        else:
            failed.append(f"Minority religion '{minority_religion}' not in eligible list.")
            religion_match = 0.0
            checks.append((10, False))

    special_ward_match = 1.0
    req_ward = rules.get("required_special_ward")
    if req_ward:
        if not special_ward or special_ward.lower() == "none":
            failed.append(f"Requires special eligibility status: {req_ward}.")
            special_ward_match = 0.0
            checks.append((15, False))
        elif req_ward.lower().split()[0] in special_ward.lower():
            passed.append(f"Special eligibility status matches ({special_ward}).")
            checks.append((15, True))
        else:
            failed.append(f"Requires '{req_ward}' status (entered {special_ward}).")
            special_ward_match = 0.0
            checks.append((15, False))

    if rules.get("requires_orphan_or_martyr"):
        orphan_ok = _to_bool(_read_student_field(student_data, extra, "orphan_status"), default=False)
        martyr_ok = "martyr" in special_ward.lower() or "orphan" in special_ward.lower()
        if orphan_ok or martyr_ok:
            passed.append("Orphan / Armed Forces Martyr ward condition met.")
            special_ward_match = 1.0
            checks.append((15, True))
        else:
            failed.append("Restricted to orphans or wards of armed forces martyrs.")
            special_ward_match = 0.0
            checks.append((15, False))

    no_double_benefit_ok = 1.0
    if rules.get("no_double_benefit") and receiving_other is not None and _to_bool(receiving_other):
        failed.append("Cannot be combined with another active scholarship (no double benefit rule).")
        no_double_benefit_ok = 0.0
        checks.append((8, False))

    if rules.get("requires_aadhaar_seeded") and aadhaar_seeded is not None and not _to_bool(aadhaar_seeded, default=True):
        missing.append("Aadhaar-seeded (NPCI mapped) bank account is mandatory for DBT disbursement.")

    if rules.get("min_domicile_years") and domicile_years is not None:
        req_yrs = float(rules["min_domicile_years"])
        if domicile_years < req_yrs:
            failed.append(f"Requires at least {int(req_yrs)} years of state domicile (entered {int(domicile_years)}).")
            checks.append((8, False))
        else:
            passed.append(f"Domicile duration ({int(domicile_years)} yrs) meets ≥ {int(req_yrs)} yrs.")
            checks.append((8, True))

    stream_match = 1.0
    eligible_streams = [s.lower() for s in (rules.get("eligible_streams") or [])]
    if eligible_streams:
        if not course_stream:
            missing.append("Course/Stream needed to confirm technical/subject eligibility.")
            stream_match = 0.5
            checks.append((8, None))
        else:
            cs_low = course_stream.lower()
            if any(st in cs_low for st in eligible_streams) or (
                any(k in cs_low for k in ["ise", "cse", "ece", "eee", "mech", "civil", "ai", "ml", "it", "software"])
                and any(k in eligible_streams for k in ["engineering", "technology", "b.e", "b.tech"])
            ):
                passed.append(f"Course stream matches ({course_stream}).")
                checks.append((8, True))
            else:
                failed.append(f"Restricted to {', '.join(rules['eligible_streams'][:4])} (you entered {course_stream}).")
                stream_match = 0.0
                checks.append((8, False))

    # Compute rule score & counts
    total_weight = sum(w for w, _ in checks)
    earned_weight = sum(w for w, out in checks if out is True)
    rule_score = round((earned_weight / total_weight) * 100) if total_weight else 0

    hard_failures_count = float(len(failed))
    missing_fields_count = float(len(missing))
    passed_fields_count = float(len(passed))
    total_checks = max(len(checks), 1)
    profile_completeness = float(total_checks - missing_fields_count) / total_checks

    feature_vector = [
        float(income_ratio),
        float(income_within),
        float(income_missing),
        float(marks_margin),
        float(marks_within),
        float(marks_missing),
        float(state_match),
        float(state_missing),
        float(cat_match),
        float(cat_missing),
        float(sub_caste_match),
        float(edu_match),
        float(edu_missing),
        float(gender_match),
        float(gender_missing),
        float(age_in_range),
        float(rural_match),
        float(first_grad_match),
        float(hosteller_match),
        float(govt_quota_match),
        float(institution_type_match),
        float(attendance_margin),
        float(backlog_ok),
        float(disability_match),
        float(religion_match),
        float(special_ward_match),
        float(no_double_benefit_ok),
        float(stream_match),
        hard_failures_count,
        missing_fields_count,
        passed_fields_count,
        profile_completeness,
    ]

    return {
        "feature_vector": feature_vector,
        "passed": passed,
        "failed": failed,
        "missing": missing,
        "rule_score": rule_score,
    }


def _ground_truth_label(eval_info):
    """Deterministic oracle label used to generate clean, consistent ML training data."""
    failed = eval_info["failed"]
    missing = eval_info["missing"]
    score = eval_info["rule_score"]
    if not failed and not missing:
        return "Eligible"
    if len(failed) == 0 and missing:
        return "Partially Eligible"
    if len(failed) == 1 and score >= 65:
        return "Partially Eligible"
    return "Not Eligible"


# ---------------------------------------------------------------------------
# Synthetic + Custom Training Dataset Builder
# ---------------------------------------------------------------------------

def _sample_student_for_scheme(scheme, mode, rng):
    """Generate a realistic student profile (eligible, boundary, partial, or ineligible)."""
    rules = _get_granular_rules(scheme)
    states = _split_csv(_get_attr(scheme, "eligible_states"))
    cats = _split_csv(_get_attr(scheme, "eligible_categories"))
    edus = _split_csv(_get_attr(scheme, "eligible_education_levels"))
    req_gender = str(_get_attr(scheme, "eligible_gender", "All") or "All").strip()
    max_inc = _to_float(_get_attr(scheme, "max_annual_income")) or 500000.0
    min_pct = _to_float(_get_attr(scheme, "min_percentage")) or 50.0

    # Pick matching defaults
    state = "Karnataka" if (not states or "all india" in states or "karnataka" in states) else states[0].title()
    cat_choices = ["General", "OBC", "SC", "ST", "EWS", "Minority"]
    if cats and "all" not in cats:
        category = cats[0].upper() if cats[0] in {"sc", "st", "obc", "ews"} else cats[0].title()
    else:
        category = rng.choice(cat_choices)

    sub_caste_choices = rules.get("allowed_sub_castes") or ["General", "Cat-1", "2A", "3A", "SC", "ST"]
    sub_caste = rng.choice(sub_caste_choices)
    if sub_caste in {"Cat-1", "2A", "2B", "3A", "3B"}:
        category = "OBC"

    slab_map = rules.get("income_limits_by_caste") or {}
    eff_inc_limit = float(slab_map.get(sub_caste, max_inc))

    edu_map = {
        "pre-matric": "Pre-Matric (Class 1–10)",
        "post-matric / puc": "Post-Matric / PUC",
        "diploma": "Diploma",
        "undergraduate": "Undergraduate",
        "postgraduate": "Postgraduate",
        "phd": "PhD",
    }
    if edus:
        norm_e = _normalize_education(edus[0])
        education_level = edu_map.get(norm_e, "Undergraduate")
    else:
        education_level = rng.choice(list(edu_map.values()))

    gender = req_gender if req_gender.lower() not in {"all", "any", ""} else rng.choice(["Female", "Male"])
    streams = rules.get("eligible_streams") or ["Engineering", "B.Sc", "Commerce", "Arts"]
    course_stream = rng.choice(streams)

    student = {
        "state": state,
        "category": category,
        "sub_caste": sub_caste,
        "gender": gender,
        "age": rng.randint(int(rules.get("min_age") or 17), int(rules.get("max_age") or 24)),
        "education_level": education_level,
        "course_stream": course_stream,
        "percentage": round(min(99.0, min_pct + rng.uniform(2.0, 28.0)), 1),
        "annual_income": round(max(20000.0, eff_inc_limit * rng.uniform(0.25, 0.92)), -2),
        "area_type": "Rural" if _to_bool(_get_attr(scheme, "requires_rural")) else rng.choice(["Urban", "Rural"]),
        "first_graduate": True if _to_bool(_get_attr(scheme, "requires_first_graduate")) else rng.choice([True, False]),
        "hostel_status": "Hosteller (Private/PG)" if rules.get("requires_hosteller") else rng.choice(["Day Scholar", "Hosteller"]),
        "admission_quota": "Government / CET Quota" if rules.get("requires_govt_quota") else rng.choice(["Government / CET Quota", "Management Quota"]),
        "institution_type": rng.choice(rules.get("allowed_institution_types") or ["Government", "Aided", "Private/Unaided"]),
        "attendance_percentage": round(rng.uniform(max(76.0, float(rules.get("min_attendance") or 75)), 98.0), 1),
        "has_backlogs": False,
        "disability_status": bool(rules.get("requires_disability")),
        "disability_percentage": 50.0 if rules.get("requires_disability") else 0.0,
        "minority_religion": rng.choice(rules.get("allowed_religions") or ["None"]),
        "special_ward": rules.get("required_special_ward") or ("Armed Forces Martyr Ward" if rules.get("requires_orphan_or_martyr") else "None"),
        "orphan_status": bool(rules.get("requires_orphan_or_martyr")),
        "receiving_other_scholarship": False,
        "aadhaar_bank_seeded": True,
        "domicile_years": 12,
    }

    if mode == "boundary_pass":
        student["annual_income"] = eff_inc_limit
        student["percentage"] = min_pct
    elif mode == "partial_missing":
        for k in rng.sample(["annual_income", "percentage", "attendance_percentage", "hostel_status", "admission_quota"], k=2):
            student[k] = None
    elif mode == "single_fail":
        choice = rng.choice(["income", "marks", "quota", "attendance"])
        if choice == "income":
            student["annual_income"] = eff_inc_limit + rng.randint(5000, 150000)
        elif choice == "marks":
            student["percentage"] = max(35.0, min_pct - rng.uniform(1.0, 12.0))
        elif choice == "quota" and rules.get("requires_govt_quota"):
            student["admission_quota"] = "Management Quota"
        else:
            student["attendance_percentage"] = 60.0
    elif mode == "ineligible":
        student["annual_income"] = eff_inc_limit + rng.randint(100000, 600000)
        student["percentage"] = max(35.0, min_pct - rng.uniform(5.0, 20.0))
        if states and "all india" not in states:
            student["state"] = "Delhi" if state != "Delhi" else "Maharashtra"
        if req_gender.lower() == "female":
            student["gender"] = "Male"
        if rules.get("requires_disability"):
            student["disability_status"] = False
        if rules.get("required_special_ward"):
            student["special_ward"] = "None"

    return student


def generate_training_dataset(schemes, samples_per_scheme=120, random_state=42):
    """Build feature matrix X and label array y across all schemes."""
    rng = random.Random(random_state)
    X = []
    y = []
    modes = ["eligible"] * 4 + ["boundary_pass"] * 2 + ["partial_missing"] * 2 + ["single_fail"] * 2 + ["ineligible"] * 3

    for scheme in schemes:
        for i in range(samples_per_scheme):
            mode = modes[i % len(modes)]
            student = _sample_student_for_scheme(scheme, mode, rng)
            info = extract_granular_features(student, scheme)
            X.append(info["feature_vector"])
            y.append(_ground_truth_label(info))

    # Append any custom verified training samples saved by admin
    if os.path.exists(CUSTOM_DATA_PATH):
        try:
            with open(CUSTOM_DATA_PATH, "r", encoding="utf-8") as f:
                custom_rows = json.load(f)
            for row in custom_rows:
                if "features" in row and "label" in row and len(row["features"]) == len(FEATURE_NAMES):
                    X.append(row["features"])
                    y.append(row["label"])
        except (OSError, ValueError):
            pass

    return np.array(X, dtype=float), np.array(y)


# ---------------------------------------------------------------------------
# Training & Persistence
# ---------------------------------------------------------------------------

def train_ml_model(schemes=None, samples_per_scheme=120):
    """Train RandomForest ML pipeline, evaluate metrics, and save to disk."""
    global _MODEL_CACHE
    if schemes is None:
        from database.seed_data import ALL_SCHEMES
        schemes = ALL_SCHEMES

    X, y = generate_training_dataset(schemes, samples_per_scheme=samples_per_scheme)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42, stratify=y
    )

    pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("clf", RandomForestClassifier(
            n_estimators=180,
            max_depth=14,
            min_samples_leaf=2,
            class_weight="balanced",
            random_state=42,
            n_jobs=-1,
        )),
    ])
    pipeline.fit(X_train, y_train)

    y_pred = pipeline.predict(X_test)
    acc = float(accuracy_score(y_test, y_pred))
    f1 = float(f1_score(y_test, y_pred, average="weighted", zero_division=0))
    prec = float(precision_score(y_test, y_pred, average="weighted", zero_division=0))
    rec = float(recall_score(y_test, y_pred, average="weighted", zero_division=0))
    cv_scores = cross_val_score(pipeline, X, y, cv=5, scoring="accuracy")
    cv_acc = float(np.mean(cv_scores))

    clf = pipeline.named_steps["clf"]
    importances = sorted(
        [
            {"feature": name, "importance": round(float(imp), 4)}
            for name, imp in zip(FEATURE_NAMES, clf.feature_importances_)
        ],
        key=lambda item: item["importance"],
        reverse=True,
    )

    metadata = {
        "model_type": "RandomForestClassifier (Scikit-Learn Pipeline + StandardScaler)",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "num_schemes": len(schemes),
        "total_samples": int(len(y)),
        "train_samples": int(len(y_train)),
        "test_samples": int(len(y_test)),
        "num_features": len(FEATURE_NAMES),
        "feature_names": FEATURE_NAMES,
        "classes": list(pipeline.classes_),
        "metrics": {
            "accuracy": round(acc, 4),
            "cv_accuracy": round(cv_acc, 4),
            "precision_weighted": round(prec, 4),
            "recall_weighted": round(rec, 4),
            "f1_weighted": round(f1, 4),
        },
        "top_features": importances[:12],
        "classification_report": classification_report(y_test, y_pred, zero_division=0),
    }

    os.makedirs(MODEL_DIR, exist_ok=True)
    joblib.dump({"pipeline": pipeline, "metadata": metadata}, MODEL_PATH)
    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    _MODEL_CACHE = {"pipeline": pipeline, "metadata": metadata}
    return metadata


def load_ml_model():
    """Load trained ML pipeline from disk (training automatically if missing)."""
    global _MODEL_CACHE
    if _MODEL_CACHE is not None:
        return _MODEL_CACHE
    if os.path.exists(MODEL_PATH):
        try:
            bundle = joblib.load(MODEL_PATH)
            _MODEL_CACHE = bundle
            return bundle
        except Exception:
            pass
    train_ml_model()
    return _MODEL_CACHE


def get_model_metadata():
    """Return saved ML model metadata & metrics without forcing heavy retrain."""
    if os.path.exists(META_PATH):
        try:
            with open(META_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            pass
    bundle = load_ml_model()
    return bundle.get("metadata", {})


# ---------------------------------------------------------------------------
# Hybrid ML + Explainable Inference
# ---------------------------------------------------------------------------

def predict_scheme_ml(student_data, scheme):
    """
    Evaluate a single (student_data, scheme) pair using the trained ML model
    combined with granular criterion-by-criterion explanations.
    """
    info = extract_granular_features(student_data, scheme)
    bundle = load_ml_model()
    pipeline = bundle["pipeline"]

    X_row = np.array([info["feature_vector"]], dtype=float)
    ml_pred = str(pipeline.predict(X_row)[0])
    probs = pipeline.predict_proba(X_row)[0]
    class_probs = {str(cls): round(float(p) * 100, 1) for cls, p in zip(pipeline.classes_, probs)}
    ml_confidence = round(float(max(probs)) * 100, 1)

    # Combine ML probability with granular rule score for transparent ranking
    eligible_prob = class_probs.get("Eligible", 0.0)
    partial_prob = class_probs.get("Partially Eligible", 0.0)
    blended_score = round(0.6 * info["rule_score"] + 0.4 * (eligible_prob + 0.5 * partial_prob))
    blended_score = max(0, min(100, blended_score))

    failed = info["failed"]
    missing = info["missing"]

    # Deterministic safety guard: if a hard rule explicitly failed, never label "Eligible"
    status = ml_pred
    if failed and status == "Eligible":
        status = "Partially Eligible" if (len(failed) == 1 and info["rule_score"] >= 65) else "Not Eligible"
    elif not failed and not missing:
        status = "Eligible"

    if status == "Eligible":
        remarks = (
            f"ML Match ({ml_confidence}% confidence): All granular criteria satisfied. "
            "Verify final guidelines on the official portal."
        )
    elif status == "Partially Eligible":
        if missing and not failed:
            remarks = f"ML Match ({ml_confidence}% confidence): No conflicts found; confirm {missing[0]}"
        else:
            remarks = f"ML Close Match ({ml_confidence}% confidence): {failed[0] if failed else 'Review missing details.'}"
    else:
        remarks = f"ML Evaluation ({ml_confidence}% confidence): {len(failed)} criterion/criteria unmet (e.g., {failed[0] if failed else 'criteria mismatch'})."

    return {
        "scheme": scheme,
        "status": status,
        "eligibility_status": status,
        "ml_predicted_status": ml_pred,
        "ml_confidence": ml_confidence,
        "ml_probabilities": class_probs,
        "match_score": blended_score,
        "rule_score": info["rule_score"],
        "passed_criteria": info["passed"],
        "failed_criteria": failed,
        "missing_info": missing,
        "remarks": remarks,
        "evaluation_mode": "ml_hybrid",
        "is_sample_result": False,
    }


if __name__ == "__main__":
    meta = train_ml_model()
    print("=== ScholarConnect ML Model Trained ===")
    print(f"Model: {meta['model_type']}")
    print(f"Schemes: {meta['num_schemes']} | Samples: {meta['total_samples']} | Features: {meta['num_features']}")
    print(f"Metrics: {meta['metrics']}")
    print(meta["classification_report"])
