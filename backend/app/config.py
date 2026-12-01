"""Runtime settings read from the environment.

Locally, export the variables in your shell (see backend/README.md). On Cloud
Run, set non-secret values as service environment variables and inject
DB_PASSWORD from Secret Manager. Nothing here is ever logged.
"""

from dataclasses import dataclass
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _int(name, default, minimum=1, maximum=None):
    raw = os.environ.get(name)
    value = default if raw in (None, "") else int(raw)
    if value < minimum or (maximum is not None and value > maximum):
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


def _bool(name, default):
    raw = os.environ.get(name, "").strip().lower()
    if raw == "":
        return default
    if raw in ("1", "true", "yes"):
        return True
    if raw in ("0", "false", "no"):
        return False
    raise ValueError(f"{name} must be true or false")


@dataclass(frozen=True)
class Settings:
    db_user: str
    db_password: str
    db_name: str
    db_host: str
    db_port: int
    # Cloud Run's Cloud SQL integration mounts /cloudsql/<PROJECT:REGION:INSTANCE>.
    # When set, it takes precedence over host/port.
    db_socket: str | None
    pool_size: int
    max_overflow: int
    pool_timeout: int
    static_dir: Path
    cache_seconds: int
    # Sessions (#8). Cookies are Secure by default; only local HTTP development
    # sets SESSION_COOKIE_SECURE=false.
    session_hours: int = 12
    cookie_secure: bool = True

    @property
    def session_cookie(self):
        # The __Host- prefix makes browsers refuse the cookie unless it is Secure,
        # host-only, and Path=/, so a sibling domain cannot set or read it.
        return "__Host-redb_session" if self.cookie_secure else "redb_session"

    @property
    def database_url(self):
        # The password is passed separately (connect_args), never in the URL.
        return f"mysql+pymysql://{self.db_user}@/{self.db_name}?charset=utf8mb4"

    def connect_args(self):
        args = {"password": self.db_password, "connect_timeout": 5,
                "init_command": "SET SESSION sql_mode='STRICT_TRANS_TABLES,"
                                "ONLY_FULL_GROUP_BY,ERROR_FOR_DIVISION_BY_ZERO,"
                                "NO_ENGINE_SUBSTITUTION'"}
        if self.db_socket:
            args["unix_socket"] = self.db_socket
        else:
            args["host"] = self.db_host
            args["port"] = self.db_port
        return args


def load_settings():
    name = os.environ.get("DB_NAME", "rareeart_demo")
    if not name.endswith("_demo"):
        raise ValueError("DB_NAME must be a synthetic demo database ending in _demo")
    return Settings(
        db_user=os.environ.get("DB_USER", "root"),
        db_password=os.environ.get("DB_PASSWORD", ""),
        db_name=name,
        db_host=os.environ.get("DB_HOST", "127.0.0.1"),
        db_port=_int("DB_PORT", 3306, maximum=65535),
        db_socket=os.environ.get("DB_SOCKET") or None,
        # Cloud Run: keep max_instances * (pool_size + max_overflow) below the
        # Cloud SQL connection limit.
        pool_size=_int("DB_POOL_SIZE", 5, maximum=50),
        max_overflow=_int("DB_MAX_OVERFLOW", 2, minimum=0, maximum=50),
        pool_timeout=_int("DB_POOL_TIMEOUT", 10, maximum=120),
        static_dir=Path(os.environ.get("STATIC_DIR", ROOT / "frontend" / "dist")),
        cache_seconds=_int("STATS_CACHE_SECONDS", 30, minimum=0, maximum=3600),
        session_hours=_int("SESSION_HOURS", 12, maximum=24 * 14),
        cookie_secure=_bool("SESSION_COOKIE_SECURE", True),
    )
