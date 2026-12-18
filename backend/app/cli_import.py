"""Import Cricsheet JSON files.
From the backend folder:   python -m app.cli_import ..\\data\\cricsheet
Add --backfill-lineups to also add the playing XI to matches imported earlier."""
import argparse
from app.database import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.migrate import ensure_schema
from app.services.importer import import_folder


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", help="folder with Cricsheet .json files")
    ap.add_argument("--limit", type=int, default=None, help="stop after N new matches (files are taken in name order, not date order)")
    ap.add_argument("--backfill-lineups", action="store_true", help="add the playing XI to matches imported earlier")
    args = ap.parse_args()

    Base.metadata.create_all(bind=engine)
    ensure_schema(engine)
    with SessionLocal() as db:
        stats = import_folder(db, args.folder, limit=args.limit, backfill=args.backfill_lineups)
    print(f"Done: {stats}")


if __name__ == "__main__":
    main()
