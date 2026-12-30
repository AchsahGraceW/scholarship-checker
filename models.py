"""
SQLAlchemy Database Models for ScholarConnect (Complete Project).

Tables:
  1. users               -> Student / Admin accounts with Werkzeug password hashes
  2. student_profiles    -> Personal, educational, family income, category & state
  3. schemes             -> Scholarship & government scheme records + rule criteria
  4. eligibility_results -> Stored rule-engine eligibility results & match scores
"""

from datetime import datetime, timezone
import json
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


def utc_now():
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    """Stores student and admin user accounts."""

    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    full_name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False, index=True)
    mobile_number = db.Column(db.String(15), nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="student")  # 'student' or 'admin'
    is_active_account = db.Column("is_active", db.Boolean, nullable=False, default=True)
    is_demo_data = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    # Relationships
    profile = db.relationship(
        "StudentProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    eligibility_results = db.relationship(
        "EligibilityResult",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    @property
    def is_active(self):
        """Used by Flask-Login to determine whether the account may log in."""
        return bool(self.is_active_account)

    @property
    def is_admin(self):
        """Return True if the user has the admin role."""
        return self.role == "admin"

    def set_password(self, raw_password):
        """Hash and store a plaintext password securely."""
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password):
        """Verify a plaintext password against the stored hash."""
        if not self.password_hash:
            return False
        return check_password_hash(self.password_hash, raw_password)

    def __repr__(self):
        return f"<User {self.id}: {self.email} ({self.role})>"


class StudentProfile(db.Model):
    """Stores personal, educational, financial, category, and state details."""

    __tablename__ = "student_profiles"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )

    # Personal details
    date_of_birth = db.Column(db.Date, nullable=True)
    age = db.Column(db.Integer, nullable=True)
    gender = db.Column(db.String(20), nullable=True)
    category = db.Column(db.String(30), nullable=True)
    disability_status = db.Column(db.Boolean, nullable=False, default=False)
    state = db.Column(db.String(60), nullable=True)
    district = db.Column(db.String(80), nullable=True)
    area_type = db.Column(db.String(20), nullable=True)  # Rural / Urban

    # Educational details
    education_level = db.Column(db.String(60), nullable=True)
    course_stream = db.Column(db.String(100), nullable=True)
    institution_name = db.Column(db.String(180), nullable=True)
    year_of_study = db.Column(db.String(30), nullable=True)
    previous_percentage = db.Column(db.Numeric(5, 2), nullable=True)

    # Financial / family details
    annual_family_income = db.Column(db.Numeric(12, 2), nullable=True)
    parent_occupation = db.Column(db.String(80), nullable=True)
    first_graduate = db.Column(db.Boolean, nullable=False, default=False)
    extra_attributes = db.Column(db.Text, nullable=True)  # JSON for granular criteria

    is_demo_data = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    # Relationships
    user = db.relationship("User", back_populates="profile")
    eligibility_results = db.relationship(
        "EligibilityResult",
        back_populates="student_profile",
    )

    def completion_percentage(self):
        """Calculate completion percentage across key profile fields."""
        fields = [
            self.age,
            self.gender,
            self.category,
            self.state,
            self.area_type,
            self.education_level,
            self.course_stream,
            self.institution_name,
            self.previous_percentage,
            self.annual_family_income,
        ]
        filled = sum(1 for value in fields if value is not None and str(value).strip() != "")
        return round((filled / len(fields)) * 100)

    def get_extra(self):
        """Parse granular extra_attributes JSON safely."""
        if not self.extra_attributes:
            return {}
        try:
            data = json.loads(self.extra_attributes)
            return data if isinstance(data, dict) else {}
        except (ValueError, TypeError):
            return {}

    def set_extra(self, data):
        """Serialize granular extra_attributes dict to JSON."""
        self.extra_attributes = json.dumps(data or {}, ensure_ascii=False)

    def __repr__(self):
        return f"<StudentProfile user_id={self.user_id} state={self.state}>"


class Scheme(db.Model):
    """Stores scholarship and government scheme details and rule criteria."""

    __tablename__ = "schemes"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    scheme_code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    scheme_name = db.Column(db.String(200), nullable=False)
    provider_name = db.Column(db.String(150), nullable=False)
    scheme_type = db.Column(db.String(50), nullable=False)
    short_description = db.Column(db.Text, nullable=False)
    full_description = db.Column(db.Text, nullable=True)

    benefits_summary = db.Column(db.String(255), nullable=False)
    benefits_details = db.Column(db.Text, nullable=True)
    eligibility_summary = db.Column(db.String(255), nullable=False)
    eligibility_criteria = db.Column(db.Text, nullable=True)

    # Structured fields used by the Phase 3 Python rule-based eligibility engine
    max_annual_income = db.Column(db.Numeric(12, 2), nullable=True)
    min_percentage = db.Column(db.Numeric(5, 2), nullable=True)
    eligible_categories = db.Column(db.String(150), nullable=True)
    eligible_states = db.Column(db.String(150), nullable=True)
    eligible_education_levels = db.Column(db.String(200), nullable=True)
    eligible_gender = db.Column(db.String(40), nullable=False, default="All")
    requires_rural = db.Column(db.Boolean, nullable=False, default=False)
    requires_first_graduate = db.Column(db.Boolean, nullable=False, default=False)
    granular_rules = db.Column(db.Text, nullable=True)  # JSON for minute ML & rule criteria
    source_portal = db.Column(db.String(100), nullable=True, default="ScholarConnect Curated")

    required_documents = db.Column(db.Text, nullable=False)
    application_process = db.Column(db.Text, nullable=False)
    application_deadline = db.Column(db.String(120), nullable=False)
    official_url = db.Column(db.String(255), nullable=False)

    # Marks unverified demonstration records vs admin-verified official records
    is_demo_data = db.Column(db.Boolean, nullable=False, default=True)
    status = db.Column(db.String(20), nullable=False, default="active")  # 'active' / 'inactive'
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    # Relationships
    eligibility_results = db.relationship(
        "EligibilityResult",
        back_populates="scheme",
        cascade="all, delete-orphan",
    )

    def documents_list(self):
        return [item.strip() for item in (self.required_documents or "").splitlines() if item.strip()]

    def steps_list(self):
        return [item.strip() for item in (self.application_process or "").splitlines() if item.strip()]

    def criteria_list(self):
        return [item.strip() for item in (self.eligibility_criteria or "").splitlines() if item.strip()]

    def get_granular_rules(self):
        """Parse granular_rules JSON safely."""
        if not self.granular_rules:
            return {}
        try:
            data = json.loads(self.granular_rules)
            return data if isinstance(data, dict) else {}
        except (ValueError, TypeError):
            return {}

    def __repr__(self):
        return f"<Scheme {self.scheme_code}: {self.scheme_name}>"


class EligibilityResult(db.Model):
    """Stores eligibility evaluation results for each student-scheme check."""

    __tablename__ = "eligibility_results"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
    )
    student_profile_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profiles.id", ondelete="SET NULL"),
        nullable=True,
    )
    scheme_id = db.Column(
        db.Integer,
        db.ForeignKey("schemes.id", ondelete="CASCADE"),
        nullable=False,
    )
    eligibility_status = db.Column(db.String(40), nullable=False, default="Eligible")
    match_score = db.Column(db.Integer, nullable=True)  # 0 to 100
    ml_confidence = db.Column(db.Float, nullable=True)  # ML probability 0.0 to 1.0
    evaluation_mode = db.Column(db.String(40), nullable=False, default="ml_hybrid")
    remarks = db.Column(db.Text, nullable=True)
    is_sample_result = db.Column(db.Boolean, nullable=False, default=False)
    checked_at = db.Column(db.DateTime, nullable=False, default=utc_now)

    # Relationships
    user = db.relationship("User", back_populates="eligibility_results")
    student_profile = db.relationship("StudentProfile", back_populates="eligibility_results")
    scheme = db.relationship("Scheme", back_populates="eligibility_results")

    def __repr__(self):
        return (
            f"<EligibilityResult id={self.id} user_id={self.user_id} "
            f"scheme_id={self.scheme_id} status={self.eligibility_status} score={self.match_score}>"
        )
