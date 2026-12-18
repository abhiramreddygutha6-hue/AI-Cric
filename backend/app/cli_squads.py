"""Load season squads from the text files in data/squads.
From the backend folder:   python -m app.cli_squads            (add --dry-run to preview)
See data/squads/README.txt for the file format."""
import argparse
import glob
import os

from app.database import Base, SessionLocal, engine
import app.models  # noqa: F401
from app.migrate import ensure_schema
from app.services.squad_import import import_squads, load_aliases
from app.services.squad_text import parse_squad_text


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=os.path.join("..", "data", "squads"))
    ap.add_argument("--aliases", default=os.path.join("..", "data", "squad_aliases.csv"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-create", action="store_true", help="do not add players who are not in the database yet")
    args = ap.parse_args()

    files = sorted(glob.glob(os.path.join(args.dir, "*.txt")))
    files = [f for f in files if os.path.basename(f).lower() != "readme.txt"]
    if not files:
        raise SystemExit(f"No squad files in {args.dir}")
    blocks, problems = [], []
    for f in files:
        b, errs = parse_squad_text(open(f, encoding="utf-8-sig").read())
        blocks += b
        problems += [f"{os.path.basename(f)}: {e}" for e in errs]

    Base.metadata.create_all(bind=engine)
    ensure_schema(engine)
    with SessionLocal() as db:
        r = import_squads(db, blocks, load_aliases(args.aliases), create_missing=not args.no_create)
        if args.dry_run:
            db.rollback()
        else:
            db.commit()
    print(f"{r['squads']} squads, {r['entries']} players placed ({r['matched']} matched an existing player, {len(r['created'])} added as new).")
    if r["created"]:
        print("Added as new players (check for spelling differences):")
        for n in r["created"][:60]:
            sim = r["similar"].get(n)
            print(f"  {n}" + (f"   similar existing: {', '.join(sim)}" if sim else ""))
        print("If one is really an existing player, add a line  squad_name,player_name  to data/squad_aliases.csv and run again.")
    for a in r["ambiguous"]:
        print("  AMBIGUOUS (several players fit):", a)
    for p in problems:
        print("  PROBLEM:", p)
    print("Dry run: nothing was saved." if args.dry_run else "Saved. Restart the backend and refresh the page.")


if __name__ == "__main__":
    main()
