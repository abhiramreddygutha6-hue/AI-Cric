from pathlib import Path

from app.database import BACKEND_ROOT, default_database_url, resolve_database_url


def test_default_sqlite_database_is_anchored_to_backend_directory():
    database_url = default_database_url()
    assert Path(database_url.database) == BACKEND_ROOT / "dev.db"


def test_relative_sqlite_url_is_also_anchored_to_backend_directory():
    database_url = resolve_database_url("sqlite:///./dev.db")
    assert Path(database_url.database) == BACKEND_ROOT / "dev.db"
