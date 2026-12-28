"""
Rule-based eligibility engine for ScholarConnect (report section 5.4).

A scheme is a list of rules (field, operator, value). A student is eligible only
when every rule is satisfied. A rule whose profile field is empty counts as not
satisfied. Each result lists the conditions that passed and failed.

NOTE: Results are preliminary. Final verification and approval are handled by the
respective government departments.
"""

import math
import operator

# Fixed lists shared by the forms, the server-side validation and the rules.
CHOICES = {
    "gender": ["Female", "Male", "Other", "Prefer not to say"],
    "category": ["General", "OBC", "SC", "ST", "EWS", "Minority"],
    "state": [
        "Karnataka", "Andhra Pradesh", "Kerala", "Maharashtra", "Tamil Nadu", "Telangana",
        "Delhi", "Gujarat", "Rajasthan", "Uttar Pradesh", "West Bengal", "Other",
    ],
    "area_type": ["Urban", "Rural"],
    "education_level": [
        "Pre-Matric (Class 1–10)", "Post-Matric / PUC", "Diploma",
        "Undergraduate", "Postgraduate", "PhD",
    ],
    "course": [
        "Class 1–10", "PUC - Science", "PUC - Commerce", "PUC - Arts",
        "Diploma - Engineering", "Diploma - Other", "B.E. / B.Tech", "B.Sc", "B.Com", "B.A",
        "BBA / BCA", "MBBS / Medical", "M.Tech", "M.Sc", "MBA / MCA", "PhD", "Other",
    ],
    "occupation": [
        "Agriculture / Farmer", "Salaried (Private)", "Salaried (Government)",
        "Self-Employed / Business", "Daily Wage / Labour", "Other",
    ],
    "first_graduate": ["yes", "no"],
}

NUMERIC_FIELDS = ("age", "income", "marks")

FIELD_LABELS = {
    "age": "Age",
    "gender": "Gender",
    "category": "Category",
    "state": "Domicile state",
    "area_type": "Area type",
    "education_level": "Education level",
    "course": "Course",
    "marks": "Marks",
    "income": "Annual family income",
    "occupation": "Parent occupation",
    "first_graduate": "First-generation graduate",
}

NUMERIC_OPERATORS = ("<=", ">=", "=")
CHOICE_OPERATORS = ("=", "in")

OPS = {
    "=": operator.eq,
    "<=": operator.le,
    ">=": operator.ge,
    "in": lambda actual, allowed: actual in allowed,
}


def split_values(value):
    """Split the comma-separated value of an 'in' rule."""
    return [part.strip() for part in str(value).split(",") if part.strip()]


def to_number(value):
    """Convert form or database input to a finite float, or None."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _actual_value(profile, field):
    """Read one profile field in the form the rules compare against."""
    value = profile.get(field)
    if field == "first_graduate":
        if value is None:
            return None
        return "yes" if value in (True, "yes", "on", "true", "1") else "no"
    if field in NUMERIC_FIELDS:
        return to_number(value)
    text = str(value or "").strip()
    return text or None


def rule_passes(profile, field, op, value):
    """True when the profile satisfies one rule."""
    actual = _actual_value(profile, field)
    if actual is None:
        return False
    if field in NUMERIC_FIELDS:
        expected = to_number(value)
        return expected is not None and OPS[op](actual, expected)
    if op == "in":
        return OPS[op](actual.lower(), [item.lower() for item in split_values(value)])
    return OPS[op](actual.lower(), str(value).strip().lower())


def is_eligible(profile, rules):
    """A scheme matches only if all of its rules are satisfied."""
    return all(rule_passes(profile, *rule) for rule in rules)


def _format_number(field, number):
    if field == "income":
        return f"₹{number:,.0f}"
    if field == "marks":
        return f"{number:g}%"
    return f"{number:g}"


def describe_rule(field, op, value):
    """Plain-language statement of what a rule requires."""
    label = FIELD_LABELS.get(field, field)
    if field in NUMERIC_FIELDS:
        word = {"<=": "at most", ">=": "at least", "=": "exactly"}[op]
        return f"{label} must be {word} {_format_number(field, to_number(value))}"
    if field == "first_graduate":
        return f"{label}: {value}"
    if op == "in":
        return f"{label} must be one of: {', '.join(split_values(value))}"
    return f"{label} must be {value}"


def explain_rule(profile, field, op, value):
    """Return (passed, message) for one rule."""
    requirement = describe_rule(field, op, value)
    actual = _actual_value(profile, field)
    if actual is None:
        return False, f"{requirement} (not provided)."
    shown = _format_number(field, actual) if field in NUMERIC_FIELDS else actual
    return rule_passes(profile, field, op, value), f"{requirement} (yours: {shown})."


def rules_of(scheme):
    """Rules as tuples, from a Scheme model or a seed-data dict."""
    if isinstance(scheme, dict):
        return [tuple(rule) for rule in scheme["rules"]]
    return [(rule.field, rule.operator, rule.value) for rule in scheme.rules]


def evaluate_scheme(profile, scheme):
    """Check one profile against one scheme and explain the outcome."""
    rules = rules_of(scheme)
    passed, failed = [], []
    for rule in rules:
        ok, message = explain_rule(profile, *rule)
        (passed if ok else failed).append(message)

    if is_eligible(profile, rules):
        status = "Eligible"
        remarks = "All listed conditions are satisfied. Verify final rules on the official portal."
    else:
        status = "Not Eligible"
        remarks = f"{len(failed)} of {len(rules)} conditions not met: {failed[0]}"

    return {
        "scheme": scheme,
        "status": status,
        "passed_criteria": passed,
        "failed_criteria": failed,
        "remarks": remarks,
    }


def evaluate_all_schemes(profile, schemes):
    """Evaluate every scheme: eligible first, then those closest to matching."""
    results = [evaluate_scheme(profile, scheme) for scheme in schemes]
    results.sort(key=lambda r: (r["status"] != "Eligible", len(r["failed_criteria"])))
    return results


def summarize_results(results):
    """Summary counts for the results page."""
    eligible = sum(1 for r in results if r["status"] == "Eligible")
    return {"total": len(results), "eligible": eligible, "not_eligible": len(results) - eligible}
