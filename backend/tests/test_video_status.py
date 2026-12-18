from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app import videos
from app.database import Base
from app.migrate import ensure_schema
from app.models import Video


def test_legacy_statuses_are_normalized_for_api():
    assert videos.external_status("uploaded") == "pending"
    assert videos.external_status("ready") == "completed"
    assert videos.external_status("processing") == "processing"


def test_startup_recovery_marks_processing_jobs_failed(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'recovery.db'}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    with sessions() as db:
        db.add(Video(id="stuck", status="processing"))
        db.add(Video(id="queued", status="pending"))
        db.add(Video(id="tracking-stuck", status="completed", tracking_status="processing"))
        db.commit()
    monkeypatch.setattr(videos, "SessionLocal", sessions)

    videos.recover_interrupted_jobs()

    with sessions() as db:
        stuck = db.get(Video, "stuck")
        queued = db.get(Video, "queued")
        tracking_stuck = db.get(Video, "tracking-stuck")
        assert stuck.status == "failed"
        assert "server restart" in stuck.error
        assert stuck.retries == 0
        assert queued.status == "pending"
        assert tracking_stuck.tracking_status == "failed"
        assert "server restart" in tracking_stuck.tracking_error
    engine.dispose()


def test_migration_adds_retry_counter_to_existing_video_table(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE videos (id VARCHAR(64) PRIMARY KEY, "
                "status VARCHAR(20), error VARCHAR(500))"
            )
        )
        connection.execute(
            text("INSERT INTO videos (id, status) VALUES ('old-video', 'ready')")
        )

    ensure_schema(engine)

    with engine.connect() as connection:
        columns = {
            row["name"]
            for row in connection.execute(text("PRAGMA table_info(videos)")).mappings()
        }
        role_overrides = {
            row["name"]
            for row in connection.execute(text("PRAGMA table_info(role_overrides)")).mappings()
        }
        created_at = connection.execute(
            text("SELECT created_at FROM videos WHERE id = 'old-video'")
        ).scalar_one()
    assert {
        "retries",
        "sha256",
        "duplicate_of",
        "tracking_status",
        "tracking_error",
        "tracking_video_path",
        "tracking_json_path",
        "created_at",
    } <= columns
    assert created_at is not None
    assert role_overrides == {"video_id", "track_id", "role", "updated_at"}
    engine.dispose()
