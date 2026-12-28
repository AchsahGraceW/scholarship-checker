"""
Configuration settings for ScholarConnect (Complete Project).

Reads MySQL connection details and secret key from environment variables
(or a local .env file) so no real passwords are hard-coded in source code.
"""

import os
from urllib.parse import quote_plus
from dotenv import load_dotenv

load_dotenv()


class Config:
    """Base Flask, Flask-Login, and SQLAlchemy (MySQL) configuration."""

    SECRET_KEY = os.getenv("SECRET_KEY", "scholarconnect-dev-secret-change-in-production")

    # Session cookie hygiene
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"

    # MySQL connection parameters
    DB_HOST = os.getenv("DB_HOST", "127.0.0.1")
    DB_PORT = os.getenv("DB_PORT", "3306")
    DB_USER = os.getenv("DB_USER", "root")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "scholarconnect_db")

    _encoded_password = quote_plus(DB_PASSWORD)
    _default_uri = (
        f"mysql+pymysql://{DB_USER}:{_encoded_password}"
        f"@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4"
    )

    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", _default_uri)
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # connect_timeout is a MySQL driver option; SQLite rejects it.
    SQLALCHEMY_ENGINE_OPTIONS = (
        {
            "pool_pre_ping": True,
            "pool_recycle": 280,
            "connect_args": {"connect_timeout": 1},
        }
        if SQLALCHEMY_DATABASE_URI.startswith("mysql")
        else {}
    )
