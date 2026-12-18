"""Add database indexes that speed up the stats queries. Safe to run more than once.
Run from the backend folder:  python -m app.cli_optimize"""
from sqlalchemy import text
from app.database import engine

INDEXES = [
    ("ix_deliveries_player_out", "deliveries", "player_out_id"),
    ("ix_deliveries_phase", "deliveries", "phase"),
    ("ix_deliveries_match_innings", "deliveries", "match_id, innings"),
    ("ix_matches_date", "matches", "match_date"),
]


def main():
    with engine.begin() as conn:
        for name, table, cols in INDEXES:
            conn.execute(text(f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({cols})"))
            print("ok", name)


if __name__ == "__main__":
    main()
