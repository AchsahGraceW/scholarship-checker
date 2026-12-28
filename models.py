"""
SQLAlchemy models for ScholarConnect (report section 4.4).

Tables:
  users      -> student and administrator accounts
  profiles   -> one student profile per user (1:1)
  schemes    -> scholarship and government scheme records
  rules      -> eligibility rules of a scheme (1:N)
  documents  -> required documents of a scheme (1:N)
"""

from datetime import datetime, timezone
from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

from eligibility_engine import split_values, to_number

db = SQLAlchemy()


def utc_now():
    """Return current UTC timestamp."""
    return datetime.now(timezone.utc)


class User(UserMixin, db.Model):
    """Stores student and admin user accounts."""

    __tablename__ = "users"

    id = db.Column("user_id", db.Integer, primary_key=True, autoincrement=True)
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

    profile = db.relationship(
        "StudentProfile",
        back_populates="user",
        uselist=False,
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

    __tablename__ = "profiles"

    id = db.Column("profile_id", db.Integer, primary_key=True, autoincrement=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.user_id", ondelete="CASCADE"),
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
    course = db.Column(db.String(100), nullable=True)
    institution_name = db.Column(db.String(180), nullable=True)
    year_of_study = db.Column(db.String(30), nullable=True)
    marks = db.Column(db.Numeric(5, 2), nullable=True)

    # Financial / family details
    income = db.Column(db.Numeric(12, 2), nullable=True)
    occupation = db.Column(db.String(80), nullable=True)
    first_graduate = db.Column(db.Boolean, nullable=False, default=False)

    is_demo_data = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    user = db.relationship("User", back_populates="profile")

    def completion_percentage(self):
        """Calculate completion percentage across key profile fields."""
        fields = [
            self.age,
            self.gender,
            self.category,
            self.state,
            self.area_type,
            self.education_level,
            self.course,
            self.institution_name,
            self.marks,
            self.income,
        ]
        filled = sum(1 for value in fields if value is not None and str(value).strip() != "")
        return round((filled / len(fields)) * 100)

    def __repr__(self):
        return f"<StudentProfile user_id={self.user_id} state={self.state}>"


class Scheme(db.Model):
    """Stores scholarship and government scheme details."""

    __tablename__ = "schemes"

    id = db.Column("scheme_id", db.Integer, primary_key=True, autoincrement=True)
    scheme_code = db.Column(db.String(40), unique=True, nullable=False, index=True)
    scheme_name = db.Column("name", db.String(200), nullable=False)
    provider_name = db.Column(db.String(150), nullable=False)
    scheme_type = db.Column(db.String(50), nullable=False)
    short_description = db.Column(db.Text, nullable=False)
    full_description = db.Column(db.Text, nullable=True)

    benefits_summary = db.Column(db.String(255), nullable=False)
    benefits_details = db.Column(db.Text, nullable=True)
    eligibility_summary = db.Column(db.String(255), nullable=False)
    eligibility_criteria = db.Column(db.Text, nullable=True)

    application_process = db.Column(db.Text, nullable=False)
    last_date = db.Column(db.Date, nullable=True)  # closing date, if announced
    official_url = db.Column(db.String(255), nullable=False)

    # Marks unverified demonstration records vs admin-verified official records
    is_demo_data = db.Column(db.Boolean, nullable=False, default=True)
    status = db.Column(db.String(20), nullable=False, default="active")  # 'active' / 'inactive'
    created_at = db.Column(db.DateTime, nullable=False, default=utc_now)
    updated_at = db.Column(
        db.DateTime, nullable=False, default=utc_now, onupdate=utc_now
    )

    rules = db.relationship(
        "Rule", back_populates="scheme", cascade="all, delete-orphan", order_by="Rule.id"
    )
    documents = db.relationship(
        "Document", back_populates="scheme", cascade="all, delete-orphan", order_by="Document.id"
    )

    # Display values derived from the rules, used by the listing and detail pages.
    def _allowed(self, field):
        values = []
        for rule in self.rules:
            if rule.field == field:
                values += split_values(rule.value)
        return ", ".join(values)

    def _limit(self, field, op):
        numbers = [to_number(r.value) for r in self.rules if r.field == field and r.operator == op]
        return numbers[0] if numbers else None

    @property
    def eligible_states(self):
        return self._allowed("state") or "All India"

    @property
    def eligible_categories(self):
        return self._allowed("category") or None

    @property
    def eligible_education_levels(self):
        return self._allowed("education_level") or None

    @property
    def eligible_gender(self):
        return self._allowed("gender") or "All"

    @property
    def eligible_occupations(self):
        return self._allowed("occupation") or None

    @property
    def min_age(self):
        return self._limit("age", ">=")

    @property
    def max_age(self):
        return self._limit("age", "<=")

    @property
    def max_annual_income(self):
        return self._limit("income", "<=")

    @property
    def min_percentage(self):
        return self._limit("marks", ">=")

    @property
    def deadline_label(self):
        return self.last_date.strftime("%d %b %Y") if self.last_date else "As per official notice"

    def documents_list(self):
        return [document.name for document in self.documents]

    def steps_list(self):
        return [item.strip() for item in (self.application_process or "").splitlines() if item.strip()]

    def criteria_list(self):
        return [item.strip() for item in (self.eligibility_criteria or "").splitlines() if item.strip()]

    def __repr__(self):
        return f"<Scheme {self.scheme_code}: {self.scheme_name}>"


class Rule(db.Model):
    """One eligibility condition: a profile field, a comparison and a value."""

    __tablename__ = "rules"

    id = db.Column("rule_id", db.Integer, primary_key=True, autoincrement=True)
    scheme_id = db.Column(
        db.Integer, db.ForeignKey("schemes.scheme_id", ondelete="CASCADE"), nullable=False, index=True
    )
    field = db.Column(db.String(40), nullable=False)
    operator = db.Column(db.String(4), nullable=False)
    value = db.Column(db.Text, nullable=False)

    scheme = db.relationship("Scheme", back_populates="rules")


class Document(db.Model):
    """One document required by a scheme."""

    __tablename__ = "documents"

    id = db.Column("doc_id", db.Integer, primary_key=True, autoincrement=True)
    scheme_id = db.Column(
        db.Integer, db.ForeignKey("schemes.scheme_id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = db.Column(db.String(255), nullable=False)

    scheme = db.relationship("Scheme", back_populates="documents")
