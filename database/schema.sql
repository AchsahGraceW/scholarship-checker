-- =====================================================================
-- ScholarConnect – Scholarship and Government Scheme Eligibility Checker
-- Complete MySQL Database Schema (matches models.py)
-- =====================================================================

CREATE DATABASE IF NOT EXISTS scholarconnect_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE scholarconnect_db;

-- 1. Users Table (Students & Admin)
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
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

-- 2. Student Profiles Table (1-to-1 with Users)
CREATE TABLE IF NOT EXISTS student_profiles (
    id INT AUTO_INCREMENT PRIMARY KEY,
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
    course_stream VARCHAR(100) NULL,
    institution_name VARCHAR(180) NULL,
    year_of_study VARCHAR(30) NULL,
    previous_percentage DECIMAL(5, 2) NULL,
    annual_family_income DECIMAL(12, 2) NULL,
    parent_occupation VARCHAR(80) NULL,
    first_graduate BOOLEAN NOT NULL DEFAULT FALSE,
    extra_attributes TEXT NULL,
    is_demo_data BOOLEAN NOT NULL DEFAULT FALSE,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_student_profiles_user
        FOREIGN KEY (user_id) REFERENCES users (id)
        ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Schemes Table
CREATE TABLE IF NOT EXISTS schemes (
    id INT AUTO_INCREMENT PRIMARY KEY,
    scheme_code VARCHAR(40) NOT NULL UNIQUE,
    scheme_name VARCHAR(200) NOT NULL,
    provider_name VARCHAR(150) NOT NULL,
    scheme_type VARCHAR(50) NOT NULL,
    short_description TEXT NOT NULL,
    full_description TEXT NULL,
    benefits_summary VARCHAR(255) NOT NULL,
    benefits_details TEXT NULL,
    eligibility_summary VARCHAR(255) NOT NULL,
    eligibility_criteria TEXT NULL,
    max_annual_income DECIMAL(12, 2) NULL,
    min_percentage DECIMAL(5, 2) NULL,
    eligible_categories VARCHAR(150) NULL,
    eligible_states VARCHAR(150) NULL,
    eligible_education_levels VARCHAR(200) NULL,
    eligible_gender VARCHAR(40) NOT NULL DEFAULT 'All',
    requires_rural BOOLEAN NOT NULL DEFAULT FALSE,
    requires_first_graduate BOOLEAN NOT NULL DEFAULT FALSE,
    granular_rules TEXT NULL,
    source_portal VARCHAR(100) NULL DEFAULT 'ScholarConnect Curated',
    required_documents TEXT NOT NULL,
    application_process TEXT NOT NULL,
    application_deadline VARCHAR(120) NOT NULL,
    official_url VARCHAR(255) NOT NULL,
    is_demo_data BOOLEAN NOT NULL DEFAULT TRUE,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_schemes_code (scheme_code),
    INDEX idx_schemes_type (scheme_type),
    INDEX idx_schemes_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Eligibility Results Table (links Users, StudentProfiles, and Schemes)
CREATE TABLE IF NOT EXISTS eligibility_results (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NULL,
    student_profile_id INT NULL,
    scheme_id INT NOT NULL,
    eligibility_status VARCHAR(40) NOT NULL DEFAULT 'Eligible',
    match_score INT NULL,
    ml_confidence FLOAT NULL,
    evaluation_mode VARCHAR(40) NOT NULL DEFAULT 'ml_hybrid',
    remarks TEXT NULL,
    is_sample_result BOOLEAN NOT NULL DEFAULT FALSE,
    checked_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_eligibility_results_user
        FOREIGN KEY (user_id) REFERENCES users (id)
        ON DELETE CASCADE,
    CONSTRAINT fk_eligibility_results_profile
        FOREIGN KEY (student_profile_id) REFERENCES student_profiles (id)
        ON DELETE SET NULL,
    CONSTRAINT fk_eligibility_results_scheme
        FOREIGN KEY (scheme_id) REFERENCES schemes (id)
        ON DELETE CASCADE,
    INDEX idx_results_user (user_id),
    INDEX idx_results_scheme (scheme_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
