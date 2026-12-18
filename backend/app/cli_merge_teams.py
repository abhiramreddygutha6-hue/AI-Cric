"""Merge renamed teams in the existing database (the app also does this automatically on startup).
From the backend folder:   python -m app.cli_merge_teams"""
from app.database import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.migrate import ensure_schema
from app.services.team_merge import merge_known_renames


def main():
    Base.metadata.create_all(bind=engine)
    ensure_schema(engine)
    with SessionLocal() as db:
        done = merge_known_renames(db)
        db.commit()
    print("\n".join(done) if done else "Nothing to merge: team names are already unified.")


if __name__ == "__main__":
    main()
