import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import sessionmaker, DeclarativeBase

BACKEND_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_ROOT / ".env", override=False)


def default_database_url() -> URL:
    return URL.create("sqlite", database=str(BACKEND_ROOT / "dev.db"))


def resolve_database_url(configured_url: str | None = None) -> URL:
    if not configured_url:
        return default_database_url()
    url = make_url(configured_url)
    if url.drivername.startswith("sqlite") and url.database and url.database != ":memory:":
        database_path = Path(url.database)
        if not database_path.is_absolute():
            url = url.set(database=str((BACKEND_ROOT / database_path).resolve()))
    return url


DATABASE_URL = resolve_database_url(os.getenv("DATABASE_URL"))
engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
