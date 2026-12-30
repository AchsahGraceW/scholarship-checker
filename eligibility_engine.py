"""
Python Rule-Based Eligibility Engine for ScholarConnect.

Compares a student's details (from a form submission or saved StudentProfile)
against every active scholarship/scheme stored in the database and produces an
explainable match result:
  - status: "Eligible" | "Partially Eligible" | "Not Eligible"
  - match_score: 0 to 100
  - passed_criteria: human-readable list of satisfied conditions
  - failed_criteria: human-readable list of unmet conditions
  - missing_info: list of optional/missing inputs needing verification
  - remarks: concise one-line summary

NOTE: Results are preliminary rule-based checks. Final verification and
approval are always handled by the respective government departments.
"""


def _split_csv(value):
    """Split a comma-separated string into normalized lowercase items."""
    if not value:
        return []
    return [part.strip().lower() for part in str(value).split(",") if part.strip()]


def _normalize_education(value):
    """Normalize education level labels so minor phrasing differences match."""
    text = (value or "").strip().lower()
    if "pre-matric" in text or "school" in text or "10" in text:
        return "pre-matric"
    if "post-matric" in text or "puc" in text or "12" in text or "11" in text:
        return "post-matric / puc"
    if "diploma" in text:
        return "diploma"
    if "undergraduate" in text or "b.e" in text or "b.tech" in text or "b.sc" in text or "ug" in text:
        return "undergraduate"
    if "postgraduate" in text or "m.tech" in text or "m.sc" in text or "mba" in text or "pg" in text:
        return "postgraduate"
    if "phd" in text or "research" in text or "doctorate" in text:
        return "phd"
    return text


def _get_attr(obj, key, default=None):
    """Read a field cleanly from either a dict or an ORM / SimpleNamespace object."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _to_float(value):
    """Safely convert numeric/string inputs to float, returning None if blank/invalid."""
    if value is None or str(value).strip() == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _to_bool(value):
    """Safely parse checkbox/boolean inputs."""
    if isinstance(value, bool):
        return value
    if value is None:
        return False
    return str(value).strip().lower() in {"true", "1", "yes", "on"}


def evaluate_scheme(student_data, scheme, use_ml=True):
    """
    Evaluate a single student profile dict against a single scheme object/dict.

    Uses the trained Scikit-Learn ML model + granular criteria extractor by
    default (`use_ml=True`), with deterministic rule-based fallback.
    """
    if use_ml:
        from ml_engine import predict_scheme_ml
        return predict_scheme_ml(student_data, scheme)

    return _evaluate_scheme_rules_only(student_data, scheme)


def _evaluate_scheme_rules_only(student_data, scheme):
    """Pure rule-based fallback evaluator."""
    passed = []
    failed = []
    missing = []

    # Read normalized student fields
    state = str(_get_attr(student_data, "state", "") or "").strip()
    category = str(_get_attr(student_data, "category", "") or "").strip()
    gender = str(_get_attr(student_data, "gender", "") or "").strip()
    area_type = str(_get_attr(student_data, "area_type", "") or "").strip()
    education_raw = str(_get_attr(student_data, "education_level", "") or "").strip()
    education = _normalize_education(education_raw)
    income = _to_float(_get_attr(student_data, "annual_income"))
    if income is None:
        income = _to_float(_get_attr(student_data, "annual_family_income"))
    percentage = _to_float(_get_attr(student_data, "percentage"))
    if percentage is None:
        percentage = _to_float(_get_attr(student_data, "previous_percentage"))
    first_graduate = _to_bool(_get_attr(student_data, "first_graduate", False))

    # Weighted checks: (weight, result) where result is True/False/None (missing)
    checks = []

    # 1. State / Domicile check (weight 20)
    eligible_states = _split_csv(_get_attr(scheme, "eligible_states"))
    if not eligible_states or "all india" in eligible_states or "all" in eligible_states:
        passed.append("Open to students across all Indian states.")
        checks.append((20, True))
    elif not state:
        missing.append("Domicile state not provided.")
        checks.append((20, None))
    elif state.lower() in eligible_states:
        passed.append(f"Domicile state matches ({state}).")
        checks.append((20, True))
    else:
        allowed_label = _get_attr(scheme, "eligible_states")
        failed.append(f"Requires domicile in {allowed_label} (you entered {state}).")
        checks.append((20, False))

    # 2. Annual family income check (weight 25)
    max_income = _to_float(_get_attr(scheme, "max_annual_income"))
    if max_income is None or max_income <= 0:
        passed.append("No strict income ceiling specified.")
        checks.append((25, True))
    elif income is None:
        missing.append("Annual family income not provided.")
        checks.append((25, None))
    elif income <= max_income:
        passed.append(f"Annual income ₹{income:,.0f} is within limit (≤ ₹{max_income:,.0f}).")
        checks.append((25, True))
    else:
        failed.append(f"Annual income ₹{income:,.0f} exceeds limit (≤ ₹{max_income:,.0f}).")
        checks.append((25, False))

    # 3. Academic marks percentage check (weight 20)
    min_pct = _to_float(_get_attr(scheme, "min_percentage"))
    if min_pct is None or min_pct <= 0:
        passed.append("No minimum marks cutoff specified.")
        checks.append((20, True))
    elif percentage is None:
        missing.append("Previous exam percentage not provided.")
        checks.append((20, None))
    elif percentage >= min_pct:
        passed.append(f"Academic score {percentage:g}% meets minimum ({min_pct:g}%).")
        checks.append((20, True))
    else:
        failed.append(f"Academic score {percentage:g}% is below minimum ({min_pct:g}%).")
        checks.append((20, False))

    # 4. Education level check (weight 15)
    eligible_edu_raw = _get_attr(scheme, "eligible_education_levels")
    eligible_edu = [_normalize_education(e) for e in _split_csv(eligible_edu_raw)]
    if not eligible_edu:
        passed.append("Applicable across multiple education levels.")
        checks.append((15, True))
    elif not education:
        missing.append("Education level not provided.")
        checks.append((15, None))
    elif education in eligible_edu:
        passed.append(f"Education level matches ({education_raw}).")
        checks.append((15, True))
    else:
        failed.append(f"Requires {eligible_edu_raw} (you entered {education_raw}).")
        checks.append((15, False))

    # 5. Category check (weight 10)
    eligible_cats = _split_csv(_get_attr(scheme, "eligible_categories"))
    if not eligible_cats or "all" in eligible_cats or "all categories" in eligible_cats:
        passed.append("Open to all categories.")
        checks.append((10, True))
    elif not category:
        missing.append("Social category not provided.")
        checks.append((10, None))
    elif category.lower() in eligible_cats:
        passed.append(f"Category matches ({category}).")
        checks.append((10, True))
    else:
        allowed_cats = _get_attr(scheme, "eligible_categories")
        failed.append(f"Open to {allowed_cats} (you entered {category}).")
        checks.append((10, False))

    # 6. Gender check (weight 10)
    eligible_gender = str(_get_attr(scheme, "eligible_gender", "All") or "All").strip()
    if eligible_gender.lower() in {"all", "any", ""}:
        passed.append("Open to all genders.")
        checks.append((10, True))
    elif not gender:
        missing.append("Gender not provided.")
        checks.append((10, None))
    elif gender.lower() == eligible_gender.lower():
        passed.append(f"Gender criteria matches ({gender}).")
        checks.append((10, True))
    else:
        failed.append(f"Restricted to {eligible_gender} students (you entered {gender}).")
        checks.append((10, False))

    # 7. Optional special conditions (rural / first graduate)
    requires_rural = _to_bool(_get_attr(scheme, "requires_rural", False))
    if requires_rural:
        if not area_type:
            missing.append("Area type (Rural/Urban) required to confirm this scheme.")
            checks.append((10, None))
        elif area_type.lower() == "rural":
            passed.append("Rural residency condition met.")
            checks.append((10, True))
        else:
            failed.append("Requires Rural background (you entered Urban).")
            checks.append((10, False))

    requires_first_grad = _to_bool(_get_attr(scheme, "requires_first_graduate", False))
    if requires_first_grad:
        if first_graduate:
            passed.append("First-generation graduate condition met.")
            checks.append((10, True))
        elif _get_attr(student_data, "first_graduate") is None:
            missing.append("First-graduate status needs confirmation on the official portal.")
            checks.append((10, None))
        else:
            failed.append("Requires being a first-generation college graduate.")
            checks.append((10, False))

    # Compute weighted match score
    total_weight = sum(weight for weight, _ in checks)
    earned_weight = sum(weight for weight, outcome in checks if outcome is True)
    match_score = round((earned_weight / total_weight) * 100) if total_weight else 0

    # Determine final preliminary eligibility status
    if not failed and not missing:
        status = "Eligible"
        remarks = "All listed preliminary criteria are satisfied. Verify final rules on the official portal."
    elif len(failed) == 0 and missing:
        status = "Partially Eligible"
        remarks = f"No conflicts found, but please verify: {missing[0]}"
    elif len(failed) == 1 and match_score >= 65:
        status = "Partially Eligible"
        remarks = f"Close match — 1 condition did not meet: {failed[0]}"
    else:
        status = "Not Eligible"
        remarks = f"{len(failed)} criterion/criteria not satisfied (e.g., {failed[0]})."

    return {
        "scheme": scheme,
        "status": status,
        "eligibility_status": status,
        "match_score": match_score,
        "passed_criteria": passed,
        "failed_criteria": failed,
        "missing_info": missing,
        "remarks": remarks,
        "is_sample_result": False,
    }


def evaluate_all_schemes(student_data, schemes):
    """
    Evaluate a student against a collection of schemes and sort results:
      1. Eligible (highest match score first)
      2. Partially Eligible (highest match score first)
      3. Not Eligible (highest match score first)
    """
    status_order = {
        "Eligible": 0,
        "Partially Eligible": 1,
        "Not Eligible": 2,
    }
    results = [evaluate_scheme(student_data, scheme) for scheme in schemes]
    results.sort(key=lambda r: (status_order.get(r["status"], 3), -r["match_score"]))
    return results


def summarize_results(results):
    """Return quick summary counts for UI metric cards."""
    return {
        "total": len(results),
        "eligible": sum(1 for r in results if r["status"] == "Eligible"),
        "partial": sum(1 for r in results if r["status"] == "Partially Eligible"),
        "not_eligible": sum(1 for r in results if r["status"] == "Not Eligible"),
    }
