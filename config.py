"""
Configuration settings for ScholarConnect.

Connection details and secrets come from environment variables (or a local
.env file), so no real passwords are written in source code.

Database, in order of priority:
  1. DATABASE_URL                  a full SQLAlchemy URL (mysql:// or sqlite:///)
  2. TIDB_HOST, TIDB_PORT, ...     set by the TiDB Cloud integration on Vercel
  3. DB_HOST, DB_PORT, ...         a local MySQL server
"""

import os
import secrets

from dotenv import load_dotenv
from sqlalchemy.engine import URL, make_url

load_dotenv()

ON_VERCEL = bool(os.getenv("VERCEL"))
LOCAL_HOSTS = {"", "127.0.0.1", "localhost", "::1"}


def _env(*names, default=""):
    """First non-empty environment variable among `names`."""
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    return default


def _flag(name, default):
    value = os.getenv(name, "").strip().lower()
    return default if not value else value in {"1", "true", "yes", "on"}


def _database_url():
    """Build the SQLAlchemy URL from the environment."""
    raw = _env("DATABASE_URL")
    if raw:
        url = make_url(raw)
        if url.drivername in ("mysql", "mysql+pymysql"):
            # Driver options such as ?sslaccept=strict are not PyMySQL arguments;
            # TLS is configured below instead.
            url = url.set(drivername="mysql+pymysql", query={"charset": "utf8mb4"})
        return url

    tidb = bool(_env("TIDB_HOST"))
    return URL.create(
        "mysql+pymysql",
        username=_env("TIDB_USER", "DB_USER", default="root"),
        password=_env("TIDB_PASSWORD", "DB_PASSWORD"),
        host=_env("TIDB_HOST", "DB_HOST", default="127.0.0.1"),
        port=int(_env("TIDB_PORT", "DB_PORT", default="4000" if tidb else "3306")),
        database=_env("TIDB_DATABASE", "DB_NAME", default="scholarconnect_db"),
        query={"charset": "utf8mb4"},
    )


def _engine_options(url):
    if not url.drivername.startswith("mysql"):
        return {}  # SQLite takes none of the MySQL driver options
    remote = (url.host or "") not in LOCAL_HOSTS
    connect_args = {"connect_timeout": 10 if remote else 1}
    # TiDB Cloud only accepts encrypted connections.
    if _flag("DB_SSL", remote and "tidbcloud.com" in (url.host or "")):
        import certifi

        connect_args.update(ssl_ca=certifi.where(), ssl_verify_cert=True, ssl_verify_identity=True)
    return {"pool_pre_ping": True, "pool_recycle": 280, "connect_args": connect_args}


_URL = _database_url()


class Config:
    """Flask, Flask-Login and SQLAlchemy configuration."""

    # A random key on Vercel keeps sessions safe even if SECRET_KEY is missing,
    # though logins then reset whenever a new server instance starts.
    SECRET_KEY = _env("SECRET_KEY") or (
        secrets.token_hex(32) if ON_VERCEL else "scholarconnect-dev-secret-change-in-production"
    )

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = ON_VERCEL  # cookies only over HTTPS on the live site

    SQLALCHEMY_DATABASE_URI = _URL.render_as_string(hide_password=False)
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = _engine_options(_URL)

    DB_HOST = _URL.host or "local file"
    DB_NAME = _URL.database or ""
    # Local database: SQLite, or MySQL on this computer. Demo accounts are created only here.
    IS_LOCAL_DB = not _URL.drivername.startswith("mysql") or DB_HOST in LOCAL_HOSTS

    # Create tables and seed schemes automatically on the first connection.
    AUTO_INIT_DB = _flag("AUTO_INIT_DB", True)
    # Administrator created on a hosted database (never shown on the site).
    ADMIN_EMAIL = _env("ADMIN_EMAIL", default="admin@scholarconnect.edu.in").lower()
    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")

    # Database banner, demo logins and connection details: off on the live site.
    SHOW_DEV_NOTICES = _flag("SHOW_DEV_NOTICES", not ON_VERCEL)
