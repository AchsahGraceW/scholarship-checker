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
from database.seed_data import ALL_SCHEMES, DEMO_SCHEMES
from eligibility_engine import evaluate_all_schemes, evaluate_scheme, summarize_results
from internet_scholarships import fetch_and_parse_scholarship_url, search_internet_scholarships
from ml_engine import get_model_metadata, train_ml_model
from models import db, EligibilityResult, Scheme, StudentProfile, User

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

class DemoSchemePreview:
    """Lightweight read-only scheme wrapper used ONLY when MySQL is unreachable."""

    def __init__(self, idx, data):
        self.id = idx
        for key, value in data.items():
            setattr(self, key, value)

    def documents_list(self):
        return [item.strip() for item in (self.required_documents or "").splitlines() if item.strip()]

    def steps_list(self):
        return [item.strip() for item in (self.application_process or "").splitlines() if item.strip()]

    def criteria_list(self):
        return [item.strip() for item in (self.eligibility_criteria or "").splitlines() if item.strip()]

    def get_granular_rules(self):
        import json
        raw = getattr(self, "granular_rules", None)
        if isinstance(raw, dict):
            return raw
        if isinstance(raw, str) and raw.strip():
            try:
                return json.loads(raw)
            except (ValueError, TypeError):
                return {}
        return {}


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
            return [DemoSchemePreview(i + 1, item) for i, item in enumerate(ALL_SCHEMES)], False, message

    return [DemoSchemePreview(i + 1, item) for i, item in enumerate(ALL_SCHEMES)], False, message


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
    """Convert StudentProfile ORM object to plain dict for the ML eligibility engine."""
    if not profile:
        return {}
    data = {
        "age": profile.age,
        "gender": profile.gender,
        "category": profile.category,
        "disability_status": bool(profile.disability_status),
        "state": profile.state,
        "area_type": profile.area_type,
        "education_level": profile.education_level,
        "course_stream": profile.course_stream,
        "previous_percentage": float(profile.previous_percentage) if profile.previous_percentage is not None else None,
        "annual_family_income": float(profile.annual_family_income) if profile.annual_family_income is not None else None,
        "first_graduate": bool(profile.first_graduate),
    }
    if hasattr(profile, "get_extra"):
        data.update(profile.get_extra())
    return data


@app.context_processor
def inject_globals():
    """Inject DB connectivity status into all templates."""
    db_connected, db_message = check_db_connection()
    return {
        "db_connected": db_connected,
        "db_status_message": db_message,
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
    """Scholarship Listing Page with real-time search, filtering & live internet search."""
    schemes, _, data_notice = load_schemes(active_only=True)
    web_query = request.args.get("web_q", "").strip()
    search_web = request.args.get("search_web") == "1" or bool(web_query)
    web_results = []
    web_status = None

    if search_web and web_query:
        web_results, web_status = search_internet_scholarships(query=web_query, max_results=10)

    scheme_types = sorted({s.scheme_type for s in schemes})
    states = sorted({s.eligible_states for s in schemes if s.eligible_states})
    return render_template(
        "scholarships.html",
        schemes=schemes,
        web_results=web_results,
        web_query=web_query,
        web_status=web_status,
        scheme_types=scheme_types,
        states=states,
        data_notice=data_notice,
    )


@app.route("/discover", methods=["GET", "POST"])
def discover_online():
    """Search the entire internet for scholarships or parse a direct scholarship URL."""
    query = request.values.get("q", "").strip()
    state = request.values.get("state", "").strip()
    category = request.values.get("category", "").strip()
    education_level = request.values.get("education_level", "").strip()
    direct_url = request.values.get("direct_url", "").strip()

    results = []
    status_info = None

    if direct_url:
        parsed_scheme, err = fetch_and_parse_scholarship_url(direct_url)
        if parsed_scheme:
            results = [parsed_scheme]
            status_info = {"ok": True, "count": 1, "message": f"Parsed scholarship details from {direct_url}"}
        else:
            status_info = {"ok": False, "count": 0, "message": f"Could not fetch URL: {err}"}
    elif query or state or category or education_level:
        results, status_info = search_internet_scholarships(
            query=query,
            state=state,
            category=category,
            education_level=education_level,
            max_results=12,
        )

    # Evaluate discovered schemes immediately if user is logged in or has last session input
    student_data = session.get("last_eligibility_input")
    if not student_data and current_user.is_authenticated and current_user.profile:
        student_data = _profile_to_dict(current_user.profile)

    evaluated_web = []
    if results and student_data:
        evaluated_web = evaluate_all_schemes(student_data, results)

    return render_template(
        "discover.html",
        query=query,
        state=state,
        category=category,
        education_level=education_level,
        direct_url=direct_url,
        results=results,
        evaluated_web=evaluated_web,
        status_info=status_info,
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
        recommended = [r for r in evaluated if r["status"] in ("Eligible", "Partially Eligible")][:4]

    saved_results_count = 0
    try:
        saved_results_count = EligibilityResult.query.filter_by(
            user_id=current_user.id, is_sample_result=False
        ).count()
    except SQLAlchemyError:
        db.session.rollback()

    eligible_count = sum(1 for r in recommended if r["status"] == "Eligible")

    return render_template(
        "dashboard.html",
        student=current_user,
        profile=profile,
        completion=completion,
        available_schemes=schemes[:5],
        recommended_results=recommended,
        total_schemes=len(schemes),
        eligible_count=eligible_count,
        saved_results_count=saved_results_count,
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
        percentage = parse_optional_float(request.form.get("previous_percentage"))
        income = parse_optional_float(request.form.get("annual_family_income"))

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
            student_profile.course_stream = request.form.get("course_stream", "").strip() or None
            student_profile.institution_name = request.form.get("institution_name", "").strip() or None
            student_profile.year_of_study = request.form.get("year_of_study", "").strip() or None
            student_profile.previous_percentage = percentage

            student_profile.annual_family_income = income
            student_profile.parent_occupation = request.form.get("parent_occupation", "").strip() or None
            student_profile.first_graduate = bool(request.form.get("first_graduate"))
            student_profile.is_demo_data = False

            db.session.commit()
            flash("Your student profile has been saved to MySQL successfully!", "success")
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
    """ML-Powered Granular Eligibility Checker Form (pre-fills from logged-in profile)."""
    if request.method == "POST":
        student_data = {
            "name": request.form.get("student_name", "").strip(),
            "age": request.form.get("age", "").strip(),
            "gender": request.form.get("gender", "").strip(),
            "education_level": request.form.get("education_level", "").strip(),
            "course_stream": request.form.get("course_stream", "").strip(),
            "percentage": request.form.get("percentage", "").strip(),
            "annual_income": request.form.get("annual_income", "").strip(),
            "occupation": request.form.get("occupation", "").strip(),
            "category": request.form.get("category", "").strip(),
            "sub_caste": request.form.get("sub_caste", "").strip(),
            "minority_religion": request.form.get("minority_religion", "").strip(),
            "state": request.form.get("state", "").strip(),
            "area_type": request.form.get("area_type", "").strip(),
            "hostel_status": request.form.get("hostel_status", "").strip(),
            "institution_type": request.form.get("institution_type", "").strip(),
            "admission_quota": request.form.get("admission_quota", "").strip(),
            "attendance_percentage": request.form.get("attendance_percentage", "").strip(),
            "domicile_years": request.form.get("domicile_years", "").strip(),
            "disability_status": bool(request.form.get("disability_status")),
            "disability_percentage": request.form.get("disability_percentage", "").strip(),
            "special_ward": request.form.get("special_ward", "").strip(),
            "first_graduate": bool(request.form.get("first_graduate")),
            "has_backlogs": bool(request.form.get("has_backlogs")),
            "receiving_other_scholarship": bool(request.form.get("receiving_other_scholarship")),
            "aadhaar_bank_seeded": bool(request.form.get("aadhaar_bank_seeded")),
            "bpl_card": bool(request.form.get("bpl_card")),
        }

        # Basic server-side sanity checks
        pct = parse_optional_float(student_data["percentage"])
        inc = parse_optional_float(student_data["annual_income"])
        if pct is None or not (0 <= pct <= 100):
            flash("Please enter a valid percentage between 0 and 100.", "danger")
            return render_template("eligibility.html", prefill=student_data), 400
        if inc is None or inc < 0:
            flash("Please enter a valid non-negative annual family income.", "danger")
            return render_template("eligibility.html", prefill=student_data), 400

        schemes, db_online, _ = load_schemes(active_only=True)
        include_web = bool(request.form.get("include_web"))
        web_query = request.form.get("web_query", "").strip()
        web_count = 0
        if include_web:
            web_schemes, _ = search_internet_scholarships(
                query=web_query or "India scholarship",
                state=student_data["state"],
                category=student_data["sub_caste"] or student_data["category"],
                education_level=student_data["education_level"],
                max_results=6,
            )
            web_count = len(web_schemes)
            schemes = list(schemes) + web_schemes

        evaluated = evaluate_all_schemes(student_data, schemes)
        summary_counts = summarize_results(evaluated)

        # Save inputs in session so /results can be refreshed safely
        session["last_eligibility_input"] = student_data

        # Persist results for local DB schemes when user is logged in and DB is reachable
        saved_to_db = False
        if current_user.is_authenticated and db_online:
            try:
                EligibilityResult.query.filter_by(user_id=current_user.id).delete()
                prof_id = current_user.profile.id if current_user.profile else None
                for res in evaluated:
                    if getattr(res["scheme"], "is_web_result", False):
                        continue
                    db.session.add(
                        EligibilityResult(
                            user_id=current_user.id,
                            student_profile_id=prof_id,
                            scheme_id=res["scheme"].id,
                            eligibility_status=res["status"],
                            match_score=res["match_score"],
                            ml_confidence=res.get("ml_confidence"),
                            evaluation_mode=res.get("evaluation_mode", "ml_hybrid"),
                            remarks=res["remarks"],
                            is_sample_result=False,
                        )
                    )
                db.session.commit()
                saved_to_db = True
            except SQLAlchemyError:
                db.session.rollback()

        web_note = f" + {web_count} live internet scheme(s)" if web_count else ""
        if saved_to_db:
            flash(
                f"ML evaluation complete{web_note}! {summary_counts['eligible']} scheme(s) matched "
                "and results were saved to your MySQL account.",
                "success",
            )
        else:
            flash(
                f"ML evaluation complete{web_note}! Found {summary_counts['eligible']} Eligible and "
                f"{summary_counts['partial']} Partially Eligible scheme(s).",
                "info",
            )

        return render_template(
            "results.html",
            results=evaluated,
            counts=summary_counts,
            summary=student_data,
            saved_to_db=saved_to_db,
        )

    # GET: prefill from logged-in profile if available
    prefill = {}
    if current_user.is_authenticated:
        prof = current_user.profile
        prefill = {
            "name": current_user.full_name,
            "age": prof.age if prof else "",
            "gender": prof.gender if prof else "",
            "education_level": prof.education_level if prof else "",
            "course_stream": prof.course_stream if prof else "",
            "percentage": prof.previous_percentage if prof and prof.previous_percentage is not None else "",
            "annual_income": int(prof.annual_family_income) if prof and prof.annual_family_income is not None else "",
            "occupation": prof.parent_occupation if prof else "",
            "category": prof.category if prof else "",
            "state": prof.state if prof else "",
            "area_type": prof.area_type if prof else "",
            "first_graduate": bool(prof.first_graduate) if prof else False,
        }

    return render_template("eligibility.html", prefill=prefill)


@app.route("/results")
def results():
    """Display the user's latest real eligibility results (from session, profile, or saved DB)."""
    schemes, db_online, _ = load_schemes(active_only=True)
    student_data = session.get("last_eligibility_input")

    if not student_data and current_user.is_authenticated and current_user.profile:
        student_data = _profile_to_dict(current_user.profile)
        student_data["name"] = current_user.full_name
        student_data["annual_income"] = student_data.get("annual_family_income")
        student_data["percentage"] = student_data.get("previous_percentage")

    if student_data:
        evaluated = evaluate_all_schemes(student_data, schemes)
        summary_counts = summarize_results(evaluated)
        return render_template(
            "results.html",
            results=evaluated,
            counts=summary_counts,
            summary=student_data,
            saved_to_db=bool(current_user.is_authenticated and db_online),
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
        "total_checks": EligibilityResult.query.count(),
    }
    return render_template(
        "admin_dashboard.html",
        schemes=schemes,
        students=students,
        stats=stats,
        ml_meta=get_model_metadata(),
    )


@app.route("/admin/ml/retrain", methods=["POST"])
@admin_required
def admin_retrain_ml():
    """Retrain the Scikit-Learn ML eligibility model on all active schemes."""
    schemes, _, _ = load_schemes(active_only=True)
    if not schemes:
        schemes = ALL_SCHEMES
    meta = train_ml_model(schemes=schemes, samples_per_scheme=120)
    flash(
        f"ML model retrained on {meta['num_schemes']} scheme(s) ({meta['total_samples']} samples) — "
        f"Accuracy: {meta['metrics']['accuracy']*100:.1f}%, CV: {meta['metrics']['cv_accuracy']*100:.1f}%.",
        "success",
    )
    return redirect(url_for("admin_dashboard"))


@app.route("/admin/schemes/import-web", methods=["POST"])
@admin_required
def admin_import_web_scheme():
    """Import a live internet-discovered scholarship into MySQL."""
    code = request.form.get("scheme_code", "").strip().upper()
    name = request.form.get("scheme_name", "").strip()
    url = request.form.get("official_url", "").strip()
    if not code or not name or not url:
        flash("Missing required fields for web scheme import.", "danger")
        return redirect(url_for("discover_online"))

    try:
        if Scheme.query.filter_by(scheme_code=code).first():
            flash(f"Scheme '{name}' is already saved in the catalog.", "info")
            return redirect(url_for("admin_dashboard"))

        scheme = Scheme(
            scheme_code=code,
            scheme_name=name,
            provider_name=request.form.get("provider_name", "Online Portal").strip(),
            scheme_type=request.form.get("scheme_type", "Online / Private Scholarship").strip(),
            short_description=request.form.get("short_description", name).strip(),
            benefits_summary=request.form.get("benefits_summary", "See official portal").strip(),
            eligibility_summary=request.form.get("eligibility_summary", "Check official portal").strip(),
            eligibility_criteria=request.form.get("eligibility_criteria", "").strip() or None,
            max_annual_income=parse_optional_float(request.form.get("max_annual_income")),
            min_percentage=parse_optional_float(request.form.get("min_percentage")),
            eligible_categories=request.form.get("eligible_categories", "General, OBC, SC, ST, EWS, Minority").strip(),
            eligible_states=request.form.get("eligible_states", "All India").strip(),
            eligible_education_levels=request.form.get("eligible_education_levels", "Undergraduate, Postgraduate").strip(),
            eligible_gender=request.form.get("eligible_gender", "All").strip(),
            granular_rules=request.form.get("granular_rules", "{}").strip(),
            source_portal=request.form.get("source_portal", "Web Discovery").strip(),
            required_documents="Aadhaar Card\nMarks Card\nIncome & Caste Certificate",
            application_process=f"Apply on {url}",
            application_deadline="Check Official Portal",
            official_url=url,
            is_demo_data=False,
            status="active",
        )
        db.session.add(scheme)
        db.session.commit()
        flash(f"Imported '{name}' into MySQL! Click 'Retrain ML Model' to include it in ML training.", "success")
    except SQLAlchemyError as exc:
        db.session.rollback()
        flash(f"Could not import scheme ({exc.__class__.__name__}).", "danger")
    return redirect(url_for("admin_dashboard"))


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
    scheme.max_annual_income = parse_optional_float(form.get("max_annual_income"))
    scheme.min_percentage = parse_optional_float(form.get("min_percentage"))
    scheme.eligible_categories = form.get("eligible_categories", "").strip() or None
    scheme.eligible_states = form.get("eligible_states", "").strip() or "All India"
    scheme.eligible_education_levels = form.get("eligible_education_levels", "").strip() or None
    scheme.eligible_gender = form.get("eligible_gender", "All").strip() or "All"
    scheme.requires_rural = bool(form.get("requires_rural"))
    scheme.requires_first_graduate = bool(form.get("requires_first_graduate"))
    scheme.required_documents = form.get("required_documents", "").strip()
    scheme.application_process = form.get("application_process", "").strip()
    scheme.application_deadline = form.get("application_deadline", "").strip()
    scheme.official_url = form.get("official_url", "").strip()
    scheme.is_demo_data = bool(form.get("is_demo_data"))
    scheme.status = form.get("status", "active").strip() or "active"


@app.route("/admin/schemes/new", methods=["GET", "POST"])
@admin_required
def admin_add_scheme():
    """Add a new scholarship or government scheme."""
    if request.method == "POST":
        code = request.form.get("scheme_code", "").strip().upper()
        name = request.form.get("scheme_name", "").strip()
        url = request.form.get("official_url", "").strip()

        if not code or not name or not url:
            flash("Scheme code, name, and official URL are required.", "danger")
            return render_template("admin_scheme_form.html", scheme=SimpleNamespace(**request.form), mode="add"), 400

        if not url.startswith(("https://", "http://")):
            flash("Official URL must start with https:// or http://", "danger")
            return render_template("admin_scheme_form.html", scheme=SimpleNamespace(**request.form), mode="add"), 400

        try:
            if Scheme.query.filter_by(scheme_code=code).first():
                flash(f"Scheme code '{code}' already exists.", "warning")
                return render_template("admin_scheme_form.html", scheme=SimpleNamespace(**request.form), mode="add"), 409

            scheme = Scheme()
            _populate_scheme_from_form(scheme, request.form)
            db.session.add(scheme)
            db.session.commit()
            flash(f"Scheme '{scheme.scheme_name}' added successfully!", "success")
            return redirect(url_for("admin_dashboard"))
        except SQLAlchemyError as exc:
            db.session.rollback()
            flash(f"Database error while adding scheme ({exc.__class__.__name__}).", "danger")
            return render_template("admin_scheme_form.html", scheme=SimpleNamespace(**request.form), mode="add"), 500

    return render_template("admin_scheme_form.html", scheme=None, mode="add")


@app.route("/admin/schemes/<int:scheme_id>/edit", methods=["GET", "POST"])
@admin_required
def admin_edit_scheme(scheme_id):
    """Edit an existing scholarship or government scheme."""
    scheme = db.session.get(Scheme, scheme_id)
    if not scheme:
        flash("Scheme not found.", "warning")
        return redirect(url_for("admin_dashboard"))

    if request.method == "POST":
        new_code = request.form.get("scheme_code", "").strip().upper()
        url = request.form.get("official_url", "").strip()

        if not url.startswith(("https://", "http://")):
            flash("Official URL must start with https:// or http://", "danger")
            return render_template("admin_scheme_form.html", scheme=scheme, mode="edit"), 400

        existing = Scheme.query.filter_by(scheme_code=new_code).first()
        if existing and existing.id != scheme.id:
            flash(f"Another scheme already uses code '{new_code}'.", "warning")
            return render_template("admin_scheme_form.html", scheme=scheme, mode="edit"), 409

        try:
            _populate_scheme_from_form(scheme, request.form)
            db.session.commit()
            flash(f"Scheme '{scheme.scheme_name}' updated successfully!", "success")
            return redirect(url_for("admin_dashboard"))
        except SQLAlchemyError as exc:
            db.session.rollback()
            flash(f"Database error while updating scheme ({exc.__class__.__name__}).", "danger")

    return render_template("admin_scheme_form.html", scheme=scheme, mode="edit")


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
            "max_annual_income": float(s.max_annual_income) if s.max_annual_income is not None else None,
            "min_percentage": float(s.min_percentage) if s.min_percentage is not None else None,
            "application_deadline": s.application_deadline,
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
            "student_profiles": StudentProfile.query.count(),
            "schemes": Scheme.query.count(),
            "eligibility_results": EligibilityResult.query.count(),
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


@app.route("/api/ml-status")
def api_ml_status():
    """Return trained ML model metadata, accuracy, and top feature importances."""
    return jsonify(get_model_metadata())


@app.route("/api/discover")
def api_discover():
    """Live internet scholarship discovery JSON endpoint."""
    q = request.args.get("q", "India scholarship").strip()
    state = request.args.get("state", "").strip()
    category = request.args.get("category", "").strip()
    education_level = request.args.get("education_level", "").strip()
    results, status_info = search_internet_scholarships(
        query=q, state=state, category=category, education_level=education_level, max_results=10
    )
    return jsonify({
        "status": status_info,
        "schemes": [
            {
                "scheme_code": s.scheme_code,
                "scheme_name": s.scheme_name,
                "provider_name": s.provider_name,
                "scheme_type": s.scheme_type,
                "eligible_states": s.eligible_states,
                "eligible_categories": s.eligible_categories,
                "max_annual_income": s.max_annual_income,
                "min_percentage": s.min_percentage,
                "official_url": s.official_url,
                "short_description": s.short_description,
            }
            for s in results
        ],
    })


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
