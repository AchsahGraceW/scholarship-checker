-- =====================================================================
-- ScholarConnect – Scholarship and Government Scheme Eligibility Checker
-- MySQL schema (matches models.py and report section 4.4)
--
-- A database created by an earlier version has different tables. Recreate it
-- (or use a new database name) before running this file.
-- =====================================================================

CREATE DATABASE IF NOT EXISTS scholarconnect_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE scholarconnect_db;

-- 1. Users (students and administrators)
CREATE TABLE IF NOT EXISTS users (
    user_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(120) NOT NULL,
    email VARCHAR(150) NOT NULL UNIQUE,
    mobile_number VARCHAR(15) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'student',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_demo_data BOOLEAN NOT NULL DEFAULT FALSE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_users_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Student profiles (1:1 with users)
CREATE TABLE IF NOT EXISTS profiles (
    profile_id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    date_of_birth DATE NULL,
    age INT NULL,
    gender VARCHAR(20) NULL,
    category VARCHAR(30) NULL,
    disability_status BOOLEAN NOT NULL DEFAULT FALSE,
    state VARCHAR(60) NULL,
    district VARCHAR(80) NULL,
    area_type VARCHAR(20) NULL,
    education_level VARCHAR(60) NULL,
    course VARCHAR(100) NULL,
    institution_name VARCHAR(180) NULL,
    year_of_study VARCHAR(30) NULL,
    marks DECIMAL(5, 2) NULL,
    income DECIMAL(12, 2) NULL,
    occupation VARCHAR(80) NULL,
    first_graduate BOOLEAN NOT NULL DEFAULT FALSE,
    is_demo_data BOOLEAN NOT NULL DEFAULT FALSE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_profiles_user
        FOREIGN KEY (user_id) REFERENCES users (user_id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Schemes
CREATE TABLE IF NOT EXISTS schemes (
    scheme_id INT AUTO_INCREMENT PRIMARY KEY,
    scheme_code VARCHAR(40) NOT NULL UNIQUE,
    name VARCHAR(200) NOT NULL,
    provider_name VARCHAR(150) NOT NULL,
    scheme_type VARCHAR(50) NOT NULL,
    short_description TEXT NOT NULL,
    full_description TEXT NULL,
    benefits_summary VARCHAR(255) NOT NULL,
    benefits_details TEXT NULL,
    eligibility_summary VARCHAR(255) NOT NULL,
    eligibility_criteria TEXT NULL,
    application_process TEXT NOT NULL,
    last_date DATE NULL,
    official_url VARCHAR(255) NOT NULL,
    is_demo_data BOOLEAN NOT NULL DEFAULT TRUE,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_schemes_code (scheme_code),
    INDEX idx_schemes_type (scheme_type),
    INDEX idx_schemes_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Eligibility rules (1:N with schemes)
CREATE TABLE IF NOT EXISTS rules (
    rule_id INT AUTO_INCREMENT PRIMARY KEY,
    scheme_id INT NOT NULL,
    field VARCHAR(40) NOT NULL,
    operator VARCHAR(4) NOT NULL,
    value TEXT NOT NULL,
    CONSTRAINT fk_rules_scheme
        FOREIGN KEY (scheme_id) REFERENCES schemes (scheme_id)
        ON DELETE CASCADE,
    INDEX idx_rules_scheme (scheme_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. Required documents (1:N with schemes)
CREATE TABLE IF NOT EXISTS documents (
    doc_id INT AUTO_INCREMENT PRIMARY KEY,
    scheme_id INT NOT NULL,
    name VARCHAR(255) NOT NULL,
    CONSTRAINT fk_documents_scheme
        FOREIGN KEY (scheme_id) REFERENCES schemes (scheme_id)
        ON DELETE CASCADE,
    INDEX idx_documents_scheme (scheme_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
