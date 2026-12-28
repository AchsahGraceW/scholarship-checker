"""
ScholarConnect – Scholarship and Government Scheme Eligibility Checker
Complete Application (Phases 1–5).

Features implemented:
  - Phase 1: Responsive Bootstrap 5 frontend + MySQL/SQLAlchemy database schema
  - Phase 2: Flask-Login authentication, Werkzeug password hashing, Student Profile CRUD
  - Phase 3: Python rule-based eligibility checking engine & result persistence
  - Phase 4: Dynamic student recommendations & Admin CRUD scheme management
  - Phase 5: Health/DB status endpoints, JSON API, validation & automated test suite
"""

from datetime import datetime
from functools import wraps
import re
from types import SimpleNamespace
from urllib.parse import urlparse

from flask import (
    Flask,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import (
    LoginManager,
    current_user,
    login_required,
    login_user,
    logout_user,
)
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from config import Config
from database.seed_data import DEMO_SCHEMES, build_scheme
from eligibility_engine import (
    CHOICES,
    FIELD_LABELS,
    NUMERIC_FIELDS,
    NUMERIC_OPERATORS,
    CHOICE_OPERATORS,
    evaluate_all_schemes,
    evaluate_scheme,
    split_values,
    summarize_results,
    to_number,
)
from models import db, Document, Rule, Scheme, StudentProfile, User

app = Flask(__name__)
app.config.from_object(Config)

# Initialize SQLAlchemy & Flask-Login
db.init_app(app)

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = "login"
login_manager.login_message = "Please log in to access this page."
login_manager.login_message_category = "warning"

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MOBILE_REGEX = re.compile(r"^[6-9]\d{9}$")


@login_manager.user_loader
def load_user(user_id):
    """Load the logged-in user for Flask-Login sessions."""
    try:
        return db.session.get(User, int(user_id))
    except (ValueError, SQLAlchemyError):
        db.session.rollback()
        return None


# ---------------------------------------------------------------------------
# Helpers & Decorators
# ---------------------------------------------------------------------------

def is_safe_next_url(target):
    """Allow only relative internal redirect URLs (prevents open redirects)."""
    if not target:
        return False
    parsed = urlparse(target)
    return parsed.scheme == "" and parsed.netloc == "" and target.startswith("/") and not target.startswith("//")


def admin_required(view_func):
    """Restrict a route to authenticated admin users."""
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if not current_user.is_authenticated:
            flash("Please log in as an administrator to access the Admin Dashboard.", "warning")
            return redirect(url_for("login", next=request.path))
        if not current_user.is_admin:
            flash("Access denied. Administrator privileges are required.", "danger")
            return redirect(url_for("dashboard"))
        return view_func(*args, **kwargs)
    return wrapped


def preview_schemes():
    """Read-only schemes built from seed data, used when the database is unreachable."""
    return [build_scheme(item, i) for i, item in enumerate(DEMO_SCHEMES, start=1)]


def check_db_connection():
    """Return (is_connected: bool, message: str), cached once per request."""
    cached = getattr(g, "_db_check_cache", None)
    if cached is not None:
        return cached
    try:
        db.session.execute(text("SELECT 1"))
        result = (True, "Connected to MySQL database.")
    except SQLAlchemyError as exc:
        db.session.rollback()
        result = (False, f"MySQL not connected ({exc.__class__.__name__}).")
    g._db_check_cache = result
    return result


def load_schemes(active_only=True):
    """Load schemes from MySQL if available; otherwise fall back to read-only demo list."""
    connected, message = check_db_connection()
    if connected:
        try:
            query = Scheme.query
            if active_only:
                query = query.filter_by(status="active")
            schemes = query.order_by(Scheme.id.asc()).all()
            if schemes:
                return schemes, True, message
            return [], True, "MySQL connected, but no schemes found. Run 'python database/seed_data.py'."
        except SQLAlchemyError as exc:
            db.session.rollback()
            message = f"MySQL tables unavailable ({exc.__class__.__name__}). Run 'python database/seed_data.py'."
            return preview_schemes(), False, message

    return preview_schemes(), False, message


def parse_optional_float(value):
    text_val = (value or "").strip()
    if not text_val:
        return None
    try:
        return float(text_val)
    except ValueError:
        return None


def parse_optional_int(value):
    text_val = (value or "").strip()
    if not text_val:
        return None
    try:
        return int(text_val)
    except ValueError:
        return None


def parse_optional_date(value):
    text_val = (value or "").strip()
    if not text_val:
        return None
    try:
        return datetime.strptime(text_val, "%Y-%m-%d").date()
    except ValueError:
        return None


def _profile_to_dict(profile):
    """Convert StudentProfile ORM object to plain dict for the eligibility engine."""
    if not profile:
        return {}
    return {
        "age": profile.age,
        "gender": profile.gender,
        "category": profile.category,
        "state": profile.state,
        "area_type": profile.area_type,
        "education_level": profile.education_level,
        "course": profile.course,
        "marks": float(profile.marks) if profile.marks is not None else None,
        "income": float(profile.income) if profile.income is not None else None,
        "occupation": profile.occupation,
        "first_graduate": bool(profile.first_graduate),
    }


@app.context_processor
def inject_globals():
    """Inject DB connectivity status into all templates."""
    db_connected, db_message = check_db_connection()
    return {
        "db_connected": db_connected,
        "db_status_message": db_message,
        "choices": CHOICES,
    }


# ---------------------------------------------------------------------------
# Public Pages
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    """Home Page."""
    schemes, _, _ = load_schemes(active_only=True)
    return render_template(
        "index.html",
        featured_schemes=schemes[:3],
        total_schemes=len(schemes),
    )


@app.route("/scholarships")
def scholarships():
    """Scholarship Listing Page with real-time search & filtering."""
    schemes, _, data_notice = load_schemes(active_only=True)
    scheme_types = sorted({s.scheme_type for s in schemes})
    states = sorted({s.eligible_states for s in schemes if s.eligible_states})
    return render_template(
        "scholarships.html",
        schemes=schemes,
        scheme_types=scheme_types,
        states=states,
        data_notice=data_notice,
    )


@app.route("/schemes/<int:scheme_id>")
def scheme_details(scheme_id):
    """Scheme Details Page (includes personalized match preview if logged in)."""
    schemes, db_online, _ = load_schemes(active_only=False)
    scheme = next((s for s in schemes if s.id == scheme_id), None)
    if scheme is None:
        flash("Selected scheme was not found.", "warning")
        return redirect(url_for("scholarships"))

    related_schemes = [s for s in schemes if s.id != scheme.id and getattr(s, "status", "active") == "active"][:3]

    user_match = None
    if current_user.is_authenticated and current_user.profile:
        user_match = evaluate_scheme(_profile_to_dict(current_user.profile), scheme)

    return render_template(
        "scheme_details.html",
        scheme=scheme,
        related_schemes=related_schemes,
        user_match=user_match,
        db_online=db_online,
    )


# ---------------------------------------------------------------------------
# Phase 2: Authentication (Register, Login, Logout)
# ---------------------------------------------------------------------------

@app.route("/register", methods=["GET", "POST"])
def register():
    """Register a new student account in MySQL with hashed password."""
    if current_user.is_authenticated:
        return redirect(url_for("admin_dashboard" if current_user.is_admin else "dashboard"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        mobile_number = request.form.get("mobile_number", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        errors = []
        if len(full_name) < 3:
            errors.append("Full name must be at least 3 characters.")
        if not EMAIL_REGEX.match(email):
            errors.append("Please enter a valid email address.")
        if not MOBILE_REGEX.match(mobile_number):
            errors.append("Please enter a valid 10-digit Indian mobile number.")
        if len(password) < 6:
            errors.append("Password must be at least 6 characters long.")
        if password != confirm_password:
            errors.append("Passwords do not match.")

        if errors:
            for err in errors:
                flash(err, "danger")
            return render_template("register.html", form_data=request.form), 400

        connected, _ = check_db_connection()
        if not connected:
            flash(
                "MySQL database is not connected. Please start MySQL, configure .env, "
                "and run 'python database/seed_data.py' before registering.",
                "warning",
            )
            return render_template("register.html", form_data=request.form), 503

        try:
            existing = User.query.filter_by(email=email).first()
            if existing:
                flash("An account with this email already exists. Please log in.", "warning")
                return render_template("register.html", form_data=request.form), 409

            user = User(
                full_name=full_name,
                email=email,
                mobile_number=mobile_number,
                role="student",
                is_demo_data=False,
            )
            user.set_password(password)
            db.session.add(user)
            db.session.flush()

            # Create an empty linked profile ready for completion
            profile = StudentProfile(user_id=user.id, is_demo_data=False)
            db.session.add(profile)
            db.session.commit()

            login_user(user)
            flash(f"Welcome to ScholarConnect, {user.full_name}! Complete your profile to get personalized recommendations.", "success")
            return redirect(url_for("profile"))
        except SQLAlchemyError as exc:
            db.session.rollback()
            flash(f"Could not create account due to a database error ({exc.__class__.__name__}).", "danger")
            return render_template("register.html", form_data=request.form), 500

    return render_template("register.html", form_data={})


@app.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate student or admin users with Flask-Login."""
    if current_user.is_authenticated:
        return redirect(url_for("admin_dashboard" if current_user.is_admin else "dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        remember = bool(request.form.get("remember_me"))

        if not EMAIL_REGEX.match(email) or not password:
            flash("Please enter a valid email and password.", "danger")
            return render_template("login.html", email=email), 400

        connected, _ = check_db_connection()
        if not connected:
            flash(
                "MySQL database is not connected. Start MySQL and run 'python database/seed_data.py' "
                "to sign in with student or admin accounts.",
                "warning",
            )
            return render_template("login.html", email=email), 503

        try:
            user = User.query.filter_by(email=email).first()
        except SQLAlchemyError as exc:
            db.session.rollback()
            flash(f"Database error during login ({exc.__class__.__name__}).", "danger")
            return render_template("login.html", email=email), 500

        if not user or not user.check_password(password):
            flash("Invalid email or password. Please try again.", "danger")
            return render_template("login.html", email=email), 401

        if not user.is_active:
            flash("This account has been deactivated. Please contact the administrator.", "danger")
            return render_template("login.html", email=email), 403

        login_user(user, remember=remember)
        flash(f"Welcome back, {user.full_name}!", "success")

        next_page = request.args.get("next")
        if is_safe_next_url(next_page):
            return redirect(next_page)
        return redirect(url_for("admin_dashboard" if user.is_admin else "dashboard"))

    return render_template("login.html", email="")


@app.route("/logout")
@login_required
def logout():
    """Log out the current user safely."""
    logout_user()
    session.pop("last_eligibility_input", None)
    flash("You have been logged out successfully.", "info")
    return redirect(url_for("index"))


# ---------------------------------------------------------------------------
# Phase 2 & 4: Student Dashboard & Profile Management
# ---------------------------------------------------------------------------

@app.route("/dashboard")
@login_required
def dashboard():
    """Dynamic Student Dashboard with real profile progress & recommendations."""
    schemes, _, _ = load_schemes(active_only=True)
    profile = current_user.profile
    completion = profile.completion_percentage() if profile else 0

    # Dynamic recommendations computed from the real eligibility engine
    recommended = []
    if profile and completion >= 30:
        evaluated = evaluate_all_schemes(_profile_to_dict(profile), schemes)
        recommended = [r for r in evaluated if r["status"] == "Eligible"][:4]

    eligible_count = 0
    if profile and completion >= 30:
        eligible_count = sum(1 for r in evaluated if r["status"] == "Eligible")

    return render_template(
        "dashboard.html",
        student=current_user,
        profile=profile,
        completion=completion,
        available_schemes=schemes[:5],
        recommended_results=recommended,
        total_schemes=len(schemes),
        eligible_count=eligible_count,
    )


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    """View and update the logged-in student's profile in MySQL."""
    student_profile = current_user.profile
    if student_profile is None:
        student_profile = StudentProfile(user_id=current_user.id, is_demo_data=False)
        db.session.add(student_profile)
        db.session.flush()

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        mobile_number = request.form.get("mobile_number", "").strip()
        age = parse_optional_int(request.form.get("age"))
        percentage = parse_optional_float(request.form.get("marks"))
        income = parse_optional_float(request.form.get("income"))

        if len(full_name) < 3:
            flash("Full name must be at least 3 characters.", "danger")
            return redirect(url_for("profile"))
        if mobile_number and not MOBILE_REGEX.match(mobile_number):
            flash("Please enter a valid 10-digit Indian mobile number.", "danger")
            return redirect(url_for("profile"))
        if age is not None and not (5 <= age <= 60):
            flash("Age must be between 5 and 60.", "danger")
            return redirect(url_for("profile"))
        if percentage is not None and not (0 <= percentage <= 100):
            flash("Previous exam percentage must be between 0 and 100.", "danger")
            return redirect(url_for("profile"))
        if income is not None and income < 0:
            flash("Annual family income cannot be negative.", "danger")
            return redirect(url_for("profile"))

        try:
            current_user.full_name = full_name
            if mobile_number:
                current_user.mobile_number = mobile_number

            student_profile.date_of_birth = parse_optional_date(request.form.get("date_of_birth"))
            student_profile.age = age
            student_profile.gender = request.form.get("gender", "").strip() or None
            student_profile.category = request.form.get("category", "").strip() or None
            student_profile.disability_status = bool(request.form.get("disability_status"))
            student_profile.state = request.form.get("state", "").strip() or None
            student_profile.district = request.form.get("district", "").strip() or None
            student_profile.area_type = request.form.get("area_type", "").strip() or None

            student_profile.education_level = request.form.get("education_level", "").strip() or None
            student_profile.course = request.form.get("course", "").strip() or None
            student_profile.institution_name = request.form.get("institution_name", "").strip() or None
            student_profile.year_of_study = request.form.get("year_of_study", "").strip() or None
            student_profile.marks = percentage

            student_profile.income = income
            student_profile.occupation = request.form.get("occupation", "").strip() or None
            student_profile.first_graduate = bool(request.form.get("first_graduate"))
            student_profile.is_demo_data = False

            db.session.commit()
            flash("Your student profile has been saved.", "success")
            return redirect(url_for("profile"))
        except SQLAlchemyError as exc:
            db.session.rollback()
            flash(f"Could not save profile ({exc.__class__.__name__}).", "danger")
            return redirect(url_for("profile"))

    return render_template(
        "profile.html",
        student=current_user,
        profile=student_profile,
        completion=student_profile.completion_percentage(),
    )


# ---------------------------------------------------------------------------
# Phase 3: Real Python Rule-Based Eligibility Checker & Results
# ---------------------------------------------------------------------------

@app.route("/eligibility", methods=["GET", "POST"])
def eligibility():
    """Eligibility Checker Form (pre-fills from logged-in student profile)."""
    if request.method == "POST":
        student_data = {
            "name": request.form.get("student_name", "").strip(),
            "age": request.form.get("age", "").strip(),
            "gender": request.form.get("gender", "").strip(),
            "education_level": request.form.get("education_level", "").strip(),
            "course": request.form.get("course", "").strip(),
            "marks": request.form.get("marks", "").strip(),
            "income": request.form.get("income", "").strip(),
            "occupation": request.form.get("occupation", "").strip(),
            "category": request.form.get("category", "").strip(),
            "state": request.form.get("state", "").strip(),
            "area_type": request.form.get("area_type", "").strip(),
            "first_graduate": bool(request.form.get("first_graduate")),
        }

        # Basic server-side sanity checks
        pct = parse_optional_float(student_data["marks"])
        inc = parse_optional_float(student_data["income"])
        if pct is None or not (0 <= pct <= 100):
            flash("Please enter a valid percentage between 0 and 100.", "danger")
            return render_template("eligibility.html", prefill=student_data), 400
        if inc is None or inc < 0:
            flash("Please enter a valid non-negative annual family income.", "danger")
            return render_template("eligibility.html", prefill=student_data), 400

        schemes, _, _ = load_schemes(active_only=True)
        evaluated = evaluate_all_schemes(student_data, schemes)
        summary_counts = summarize_results(evaluated)

        # Save inputs in session so /results can be refreshed safely
        session["last_eligibility_input"] = student_data

        flash(
            f"Eligibility check complete. You are eligible for {summary_counts['eligible']} "
            f"of {summary_counts['total']} scheme(s).",
            "info",
        )
        return render_template(
            "results.html",
            results=evaluated,
            counts=summary_counts,
            summary=student_data,
        )

    # GET: prefill from logged-in profile if available
    prefill = {}
    if current_user.is_authenticated:
        prof = current_user.profile
        prefill = _profile_to_dict(prof)
        prefill["name"] = current_user.full_name
        if prof:
            prefill["marks"] = prof.marks if prof.marks is not None else ""
            prefill["income"] = int(prof.income) if prof.income is not None else ""

    return render_template("eligibility.html", prefill=prefill)


@app.route("/results")
def results():
    """Display the latest eligibility results (from the session or the saved profile)."""
    schemes, _, _ = load_schemes(active_only=True)
    student_data = session.get("last_eligibility_input")

    if not student_data and current_user.is_authenticated and current_user.profile:
        student_data = _profile_to_dict(current_user.profile)
        student_data["name"] = current_user.full_name

    if student_data:
        evaluated = evaluate_all_schemes(student_data, schemes)
        return render_template(
            "results.html",
            results=evaluated,
            counts=summarize_results(evaluated),
            summary=student_data,
        )

    flash("Enter your details below to run a personalized eligibility check.", "info")
    return redirect(url_for("eligibility"))


# ---------------------------------------------------------------------------
# Phase 4: Admin Dashboard & Scheme CRUD Management
# ---------------------------------------------------------------------------

@app.route("/admin")
@admin_required
def admin_dashboard():
    """Admin dashboard with overview statistics, scheme management, and student list."""
    connected, _ = check_db_connection()
    if not connected:
        flash("MySQL database is not connected.", "warning")
        return redirect(url_for("index"))

    schemes = Scheme.query.order_by(Scheme.id.desc()).all()
    students = User.query.filter_by(role="student").order_by(User.created_at.desc()).limit(10).all()
    stats = {
        "total_schemes": len(schemes),
        "active_schemes": sum(1 for s in schemes if s.status == "active"),
        "demo_schemes": sum(1 for s in schemes if s.is_demo_data),
        "total_students": User.query.filter_by(role="student").count(),
    }
    return render_template(
        "admin_dashboard.html",
        schemes=schemes,
        students=students,
        stats=stats,
    )


def _rules_from_form(form):
    """Read the rule rows of the admin form. Returns (rows, errors)."""
    rows, errors = [], []
    submitted = zip(form.getlist("rule_field"), form.getlist("rule_operator"), form.getlist("rule_value"))
    for number, (field, op, value) in enumerate(submitted, start=1):
        field, op, value = field.strip(), op.strip(), value.strip()
        if not field and not value:
            continue
        rows.append((field, op, value))
        if field in NUMERIC_FIELDS:
            amount = to_number(value)
            if op not in NUMERIC_OPERATORS or amount is None or amount < 0:
                errors.append(f"Rule {number}: {FIELD_LABELS[field]} needs <=, >= or = and a non-negative number.")
        elif field in CHOICES:
            options = {item.lower(): item for item in CHOICES[field]}
            chosen = split_values(value) if op == "in" else [value]
            if op not in CHOICE_OPERATORS or not chosen or any(c.lower() not in options for c in chosen):
                errors.append(
                    f"Rule {number}: {FIELD_LABELS[field]} needs = or in, with values from: "
                    f"{', '.join(CHOICES[field])}."
                )
            else:
                rows[-1] = (field, op, ", ".join(options[c.lower()] for c in chosen))
        else:
            errors.append(f"Rule {number}: choose a field.")
    return rows, errors


def _documents_from_form(form):
    return [line.strip() for line in form.get("required_documents", "").splitlines() if line.strip()]


def _scheme_form_errors(form):
    rules, errors = _rules_from_form(form)
    if not all(form.get(key, "").strip() for key in ("scheme_code", "scheme_name", "official_url")):
        errors.append("Scheme code, name, and official URL are required.")
    elif not form.get("official_url", "").strip().startswith(("https://", "http://")):
        errors.append("Official URL must start with https:// or http://")
    if not rules:
        errors.append("Add at least one eligibility rule.")
    if not _documents_from_form(form):
        errors.append("List at least one required document.")
    if form.get("last_date", "").strip() and parse_optional_date(form.get("last_date")) is None:
        errors.append("Last date must be a valid date.")
    return errors


def _populate_scheme_from_form(scheme, form):
    """Apply validated form fields onto a Scheme ORM instance."""
    scheme.scheme_code = form.get("scheme_code", "").strip().upper()
    scheme.scheme_name = form.get("scheme_name", "").strip()
    scheme.provider_name = form.get("provider_name", "").strip()
    scheme.scheme_type = form.get("scheme_type", "").strip()
    scheme.short_description = form.get("short_description", "").strip()
    scheme.full_description = form.get("full_description", "").strip() or None
    scheme.benefits_summary = form.get("benefits_summary", "").strip()
    scheme.benefits_details = form.get("benefits_details", "").strip() or None
    scheme.eligibility_summary = form.get("eligibility_summary", "").strip()
    scheme.eligibility_criteria = form.get("eligibility_criteria", "").strip() or None
    scheme.application_process = form.get("application_process", "").strip()
    scheme.last_date = parse_optional_date(form.get("last_date"))
    scheme.official_url = form.get("official_url", "").strip()
    scheme.is_demo_data = bool(form.get("is_demo_data"))
    scheme.status = form.get("status", "active").strip() or "active"
    scheme.rules = [Rule(field=f, operator=op, value=v) for f, op, v in _rules_from_form(form)[0]]
    scheme.documents = [Document(name=name) for name in _documents_from_form(form)]


def _render_scheme_form(scheme, mode, status=200):
    """Show the add/edit form; after a failed submit, keep what the admin typed."""
    if request.method == "POST":
        scheme = SimpleNamespace(**request.form.to_dict())
        scheme.last_date = parse_optional_date(request.form.get("last_date"))
        rule_rows = _rules_from_form(request.form)[0]
        documents_text = request.form.get("required_documents", "")
    else:
        rule_rows = [(r.field, r.operator, r.value) for r in scheme.rules] if scheme else []
        documents_text = "\n".join(scheme.documents_list()) if scheme else ""
    return render_template(
        "admin_scheme_form.html",
        scheme=scheme,
        mode=mode,
        rule_rows=rule_rows or [("", "", "")],
        documents_text=documents_text,
        field_labels=FIELD_LABELS,
    ), status


@app.route("/admin/schemes/new", methods=["GET", "POST"])
@admin_required
def admin_add_scheme():
    """Add a new scholarship or government scheme."""
    if request.method == "POST":
        errors = _scheme_form_errors(request.form)
        if errors:
            for error in errors:
                flash(error, "danger")
            return _render_scheme_form(None, "add", 400)

        code = request.form.get("scheme_code", "").strip().upper()
        try:
            if Scheme.query.filter_by(scheme_code=code).first():
                flash(f"Scheme code '{code}' already exists.", "warning")
                return _render_scheme_form(None, "add", 409)

            scheme = Scheme()
            _populate_scheme_from_form(scheme, request.form)
            db.session.add(scheme)
            db.session.commit()
            flash(f"Scheme '{scheme.scheme_name}' added successfully!", "success")
            return redirect(url_for("admin_dashboard"))
        except SQLAlchemyError as exc:
            db.session.rollback()
            flash(f"Database error while adding scheme ({exc.__class__.__name__}).", "danger")
            return _render_scheme_form(None, "add", 500)

    return _render_scheme_form(None, "add")


@app.route("/admin/schemes/<int:scheme_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_edit_scheme(scheme_id):
    """Edit an existing scholarship or government scheme."""
    scheme = db.session.get(Scheme, scheme_id)
    if not scheme:
        flash("Scheme not found.", "warning")
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        errors = _scheme_form_errors(request.form)
        if errors:
            for error in errors:
                flash(error, "danger")
            return _render_scheme_form(scheme, "edit", 400)

        new_code = request.form.get("scheme_code", "").strip().upper()
        existing = Scheme.query.filter_by(scheme_code=new_code).first()
        if existing and existing.id != scheme.id:
            flash(f"Another scheme already uses code '{new_code}'.", "warning")
            return _render_scheme_form(scheme, "edit", 409)

        try:
            _populate_scheme_from_form(scheme, request.form)
            db.session.commit()
            flash(f"Scheme '{scheme.scheme_name}' updated successfully!", "success")
            return redirect(url_for("admin_dashboard"))
        except SQLAlchemyError as exc:
            db.session.rollback()
            flash(f"Database error while updating scheme ({exc.__class__.__name__}).", "danger")

    return _render_scheme_form(scheme, "edit")


@app.route("/admin/schemes/<int:scheme_id>/toggle-status", methods=["POST"])
@admin_required
def admin_toggle_scheme(scheme_id):
    """Toggle a scheme between active and inactive."""
    scheme = db.session.get(Scheme, scheme_id)
    if not scheme:
        flash("Scheme not found.", "warning")
        return redirect(url_for("admin_dashboard"))

    try:
        scheme.status = "inactive" if scheme.status == "active" else "active"
        db.session.commit()
        flash(f"'{scheme.scheme_name}' is now {scheme.status}.", "info")
    except SQLAlchemyError as exc:
        db.session.rollback()
        flash(f"Could not update status ({exc.__class__.__name__}).", "danger")
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/schemes/<int:scheme_id>/delete", methods=["POST"])
@admin_required
def admin_delete_scheme(scheme_id):
    """Delete a scheme from MySQL."""
    scheme = db.session.get(Scheme, scheme_id)
    if not scheme:
        flash("Scheme not found.", "warning")
        return redirect(url_for("admin_dashboard"))

    name = scheme.scheme_name
    try:
        db.session.delete(scheme)
        db.session.commit()
        flash(f"Scheme '{name}' was deleted.", "info")
    except SQLAlchemyError as exc:
        db.session.rollback()
        flash(f"Could not delete scheme ({exc.__class__.__name__}).", "danger")
    return redirect(url_for("admin_dashboard"))


# ---------------------------------------------------------------------------
# Phase 5: Integration APIs & Health / DB Status Checks
# ---------------------------------------------------------------------------

@app.route("/api/schemes")
def api_schemes():
    """Public read-only JSON endpoint returning active schemes."""
    schemes, db_online, _ = load_schemes(active_only=True)
    payload = [
        {
            "id": s.id,
            "scheme_code": s.scheme_code,
            "scheme_name": s.scheme_name,
            "provider_name": s.provider_name,
            "scheme_type": s.scheme_type,
            "benefits_summary": s.benefits_summary,
            "eligibility_summary": s.eligibility_summary,
            "eligible_states": s.eligible_states,
            "max_annual_income": s.max_annual_income,
            "min_percentage": s.min_percentage,
            "last_date": s.last_date.isoformat() if s.last_date else None,
            "official_url": s.official_url,
            "is_demo_data": bool(s.is_demo_data),
        }
        for s in schemes
    ]
    return jsonify({
        "source": "mysql" if db_online else "demo_preview",
        "count": len(payload),
        "schemes": payload,
    })


@app.route("/db-status")
def db_status():
    """Verify MySQL connectivity and report table counts."""
    connected, message = check_db_connection()
    if not connected:
        return jsonify({
            "connected": False,
            "database": app.config["DB_NAME"],
            "host": app.config["DB_HOST"],
            "message": message,
        }), 503

    try:
        counts = {
            "users": User.query.count(),
            "profiles": StudentProfile.query.count(),
            "schemes": Scheme.query.count(),
            "rules": Rule.query.count(),
            "documents": Document.query.count(),
        }
        return jsonify({
            "connected": True,
            "database": app.config["DB_NAME"],
            "host": app.config["DB_HOST"],
            "message": message,
            "tables": counts,
        }), 200
    except SQLAlchemyError as exc:
        db.session.rollback()
        return jsonify({
            "connected": True,
            "database": app.config["DB_NAME"],
            "message": f"Connected to MySQL, but tables may not be created yet: {exc.__class__.__name__}",
        }), 200


@app.route("/health")
def health():
    """Simple health check endpoint."""
    return jsonify({"status": "ok", "app": "ScholarConnect", "version": "1.0"})


# ---------------------------------------------------------------------------
# Error Handlers
# ---------------------------------------------------------------------------

@app.errorhandler(404)
def page_not_found(error):
    schemes, _, _ = load_schemes(active_only=True)
    flash("The page you requested was not found.", "warning")
    return render_template("index.html", featured_schemes=schemes[:3], total_schemes=len(schemes)), 404


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
