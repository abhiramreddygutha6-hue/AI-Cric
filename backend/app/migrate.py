"""Add columns that newer versions of the app need to an existing database. Safe to run any number of times."""
from sqlalchemy import inspect, text

NEW_COLUMNS = {
    "players": {"short_name": "VARCHAR(100)", "photo_url": "VARCHAR(400)", "photo_credit": "VARCHAR(400)",
                "country": "VARCHAR(60)", "is_overseas": "BOOLEAN"},
    "videos": {
        "retries": "INTEGER NOT NULL DEFAULT 0",
        "sha256": "VARCHAR(64)",
        "duplicate_of": "VARCHAR(64)",
        "tracking_status": "VARCHAR(20)",
        "tracking_error": "VARCHAR(500)",
        "tracking_video_path": "VARCHAR(500)",
        "tracking_json_path": "VARCHAR(500)",
        "created_at": "TIMESTAMP",
    },
}


def ensure_schema(engine):
    insp = inspect(engine)
    with engine.begin() as conn:
        for table, cols in NEW_COLUMNS.items():
            if not insp.has_table(table):
                continue
            have = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in cols.items():
                if name not in have:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
        if insp.has_table("players"):
            conn.execute(text("UPDATE players SET short_name = name WHERE short_name IS NULL"))
        if insp.has_table("videos"):
            conn.execute(
                text("UPDATE videos SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL")
            )
        conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS role_overrides ("
                "video_id VARCHAR(64) NOT NULL, "
                "track_id INTEGER NOT NULL, "
                "role VARCHAR(20) NOT NULL, "
                "updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP, "
                "PRIMARY KEY (video_id, track_id), "
                "FOREIGN KEY(video_id) REFERENCES videos(id) ON DELETE CASCADE)"
            )
        )
