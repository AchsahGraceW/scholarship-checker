# ScholarConnect – Scholarship and Government Scheme Eligibility Checker

**Complete Project (Phases 1–5)**

Developed for the College Community Project at **Dr. Ambedkar Institute of Technology, Bengaluru**  
**Programme:** Information Science and Engineering (2026–2027)  
**Team:** Achsah Grace.W (`1DA25IS003`), Amrutha.A (`1DA25IS011`), Ashitha.R (`1DA25IS014`), Ashwini (`1DA25IS016`)  
**Mentor:** Professor Dr. Girija S

---

## 1. Completed Project Features (Phases 1–5)

- **Phase 1 – Frontend & Database Design:** Responsive blue-and-white Bootstrap 5 website (`index`, `scholarships`, `scheme_details`, `register`, `login`, `dashboard`, `profile`, `eligibility`, `results`) + MySQL schema via SQLAlchemy.
- **Phase 2 – Authentication & Profile Management:** Registration, Login, Logout using **Flask-Login** and **Werkzeug** password hashing, safe redirects, server-side validation, and MySQL-backed Student Profile editing with live completeness percentage.
- **Phase 3 – Python Rule-Based Eligibility Engine:** Each scheme has its own rules (field, operator, value) stored in the database (`eligibility_engine.py`). A student is **Eligible** only when every rule is met; otherwise the result is **Not Eligible** and lists the conditions that passed and failed. Rules can check age, gender, category, state, area type, education level, course, marks, income, parent occupation and first-graduate status.
- **Phase 4 – Recommendations & Admin Management:** The Student Dashboard lists the schemes the saved profile is eligible for. The **Admin Dashboard** (`/admin`) can add, edit, activate or delete schemes together with their rules and required documents, and view registered students.
- **Phase 5 – Testing & Integration:** Public JSON endpoint (`/api/schemes`), database health endpoint (`/db-status`), engine unit tests, and the report's valid and invalid test cases (`tests/test_report_cases.py`).

---

## 2. Technology Stack (Strictly Followed)

| Layer | Technology |
| :--- | :--- |
| Frontend | HTML5, CSS3, JavaScript (ES6), Bootstrap 5.3, Bootstrap Icons |
| Backend | Python Flask, Flask-Login, Werkzeug Security |
| Eligibility Engine | Rule-based Python module (`eligibility_engine.py`) |
| Database | MySQL (via PyMySQL) or SQLite, through SQLAlchemy |
| Tools | Visual Studio Code, Git & GitHub |

---

## 3. Project Structure

```text
scholarship_checker/
├── app.py                     # Main Flask app (all student, auth, eligibility, admin & API routes)
├── config.py                  # MySQL + SQLAlchemy + session config (reads .env)
├── models.py                  # SQLAlchemy models (users, profiles, schemes, rules, documents)
├── eligibility_engine.py      # Python rule-based matching & recommendation engine
├── requirements.txt           # Python dependencies
├── .env.example               # Sample environment configuration
├── README.md                  # Full setup, accounts & testing guide
├── database/
│   ├── schema.sql             # MySQL DDL schema
│   └── seed_data.py           # Creates tables & inserts demo schemes, student & admin accounts
├── tests/
│   ├── test_eligibility.py    # Unit tests for eligibility engine rules & edge cases
│   └── test_report_cases.py   # Report Tables 6.1 and 6.2, run against the app
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── register.html
│   ├── login.html
│   ├── dashboard.html
│   ├── profile.html
│   ├── scholarships.html
│   ├── eligibility.html
│   ├── results.html
│   ├── scheme_details.html
│   ├── admin_dashboard.html
│   └── admin_scheme_form.html
└── static/
    ├── css/style.css
    ├── js/main.js
    └── images/
        ├── hero-illustration.svg
        └── about-illustration.svg
```

---

## 4. Seeded Demo Accounts (After Running `seed_data.py`)

| Role | Email | Password |
| :--- | :--- | :--- |
| **Student** | `student.demo@scholarconnect.edu.in` | `Student@123` |
| **Admin** | `admin@scholarconnect.edu.in` | `Admin@123` |

> **Important Disclaimer:** All 8 seeded schemes use **demonstration figures** (created from the portal references in your synopsis/PPT: NSP, Karnataka SSP, UMANG, Digital India, DBT Bharat) and are marked `is_demo_data=True`. Use the **Admin Dashboard** (`/admin`) to edit or replace them with current verified government notifications.

---

## 5. How to Run in VS Code (Windows PowerShell)

1. **Open the folder in VS Code:**
   `File → Open Folder… → C:\Users\ASHITHA R\.gemini\antigravity\scratch\scholarship_checker`

2. **Create and activate a virtual environment, then install dependencies:**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
   *(If PowerShell blocks script activation, run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` once.)*

3. **Create the MySQL database** (in MySQL Workbench or CLI):
   ```sql
   CREATE DATABASE IF NOT EXISTS scholarconnect_db
       CHARACTER SET utf8mb4
       COLLATE utf8mb4_unicode_ci;
   ```

4. **Configure `.env`:**
   ```powershell
   Copy-Item .env.example .env
   ```
   Open `.env` and set your real `DB_PASSWORD` (and change `SECRET_KEY`).

5. **Create all 5 tables & seed demo schemes, student, and admin accounts:**
   ```powershell
   python database/seed_data.py
   ```

6. **Run the web application:**
   ```powershell
   python app.py
   ```
   Open **`http://127.0.0.1:5000`** in your browser.

---

**No MySQL?** Set `DATABASE_URL` to use a local SQLite file instead, then run steps 5 and 6:
```powershell
$env:DATABASE_URL = "sqlite:///scholarconnect.db"
```

**Upgrading from an earlier version:** the table layout changed, so use a new, empty database.

**Live site (Vercel + TiDB Cloud):** add the TiDB Cloud integration to the Vercel project, then set `SECRET_KEY`, `ADMIN_EMAIL` and `ADMIN_PASSWORD` under *Settings → Environment Variables*. On its first connection the app creates the tables, the schemes and that administrator. Demo accounts are only created on a local database, and the database banner is hidden on Vercel.

---

## 6. Key URLs & Verification

- **Home:** `http://127.0.0.1:5000/`
- **Scholarships (Search & Filter):** `http://127.0.0.1:5000/scholarships`
- **Eligibility Checker:** `http://127.0.0.1:5000/eligibility`
- **Student Dashboard (Login required):** `http://127.0.0.1:5000/dashboard`
- **Admin Dashboard (Admin login required):** `http://127.0.0.1:5000/admin`
- **JSON API:** `http://127.0.0.1:5000/api/schemes`
- **Database Status:** `http://127.0.0.1:5000/db-status`

---

## 7. Run Automated Unit Tests

```powershell
python -m unittest discover -s tests -v
```
