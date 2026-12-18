import hashlib
import json
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import progress, videos
from app.database import Base, get_db
from app.models import Video
from app.services import video_storage
from make_fixtures import make_fixtures


def _client_for(database_sessions):
    app = FastAPI()
    app.include_router(videos.router)
    app.include_router(progress.router)

    def override_get_db():
        db = database_sessions()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def test_video_list_and_detail_return_consistent_metadata_and_frame_urls(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'video-contract.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False)
    storage_root = tmp_path / "storage" / "videos"
    monkeypatch.setattr(videos, "STORAGE_ROOT", storage_root)
    monkeypatch.setattr(video_storage, "STORAGE_ROOT", storage_root)

    current_folder = storage_root / "current"
    frames = current_folder / "frames"
    frames.mkdir(parents=True)
    (frames / "000000.jpg").write_bytes(b"jpeg-frame")
    (current_folder / "metadata.json").write_text(
        json.dumps(
            {
                "shots": [
                    {
                        "start_s": 0.0,
                        "end_s": 2.0,
                        "classification": "MAIN_CAMERA",
                        "reason": None,
                        "scores": {"stability_score": 0.9},
                    },
                    {
                        "start_s": 2.0,
                        "end_s": 4.0,
                        "classification": "REJECT",
                        "reason": "crowd",
                        "scores": {"edge_density": 0.2},
                    },
                ],
                "kept_frame_count": 1,
                "rejected_frame_count": 60,
                "reject_reasons": {"crowd": 1},
            }
        ),
        encoding="utf-8",
    )
    (storage_root / "legacy" / "frames").mkdir(parents=True)
    (storage_root / "legacy" / "frames" / "legacy.jpg").write_bytes(b"old-frame")
    with sessions() as db:
        db.add(
            Video(
                id="current",
                filename="delivery.mp4",
                status="completed",
                duration_s=4.0,
                fps=30.0,
                width=640,
                height=360,
                frame_count=1,
            )
        )
        db.add(
            Video(
                id="legacy",
                filename="old.mp4",
                status="ready",
                duration_s=4.0,
                fps=30.0,
                width=640,
                height=360,
                frame_count=12,
            )
        )
        db.commit()

    with _client_for(sessions) as client:
        listed = client.get("/api/videos").json()
        current = next(video for video in listed if video["id"] == "current")
        legacy = client.get("/api/videos/legacy").json()
        detail = client.get("/api/videos/current").json()
        frame_response = client.get(current["frame_urls"][0])

    assert current["status"] == "completed"
    assert current["duration"] == 4.0
    assert current["resolution"] == {"width": 640, "height": 360}
    assert current["shots"][0]["label"] == "main_camera"
    assert current["shots"][0]["scores"] == {"stability_score": 0.9}
    assert current["main_camera_percent"] == 50.0
    assert current["kept_frame_count"] == 1
    assert current["rejected_frame_count"] == 60
    assert current["reject_reasons"] == {"crowd": 1}
    assert current["created_at"]
    assert current["frame_urls"] == ["/api/videos/current/frames/000000.jpg"]
    assert frame_response.status_code == 200
    assert frame_response.content == b"jpeg-frame"
    assert detail["shots"] == current["shots"]
    assert detail["error"] is None

    assert legacy["status"] == "completed"
    assert legacy["metadata_available"] is False
    assert legacy["kept_frame_count"] == 0
    assert legacy["frame_urls"] == []
    engine.dispose()


def test_legacy_video_uses_original_file_timestamp_when_created_at_is_missing(
    tmp_path,
    monkeypatch,
):
    from datetime import datetime

    storage_root = tmp_path / "storage" / "videos"
    original = storage_root / "legacy" / "original.mp4"
    original.parent.mkdir(parents=True)
    original.write_bytes(b"legacy-video")
    monkeypatch.setattr(videos, "STORAGE_ROOT", storage_root)

    serialized = videos._serialize_video(
        Video(id="legacy", filename="legacy.mp4", status="ready")
    )

    assert datetime.fromisoformat(serialized["created_at"])


def test_video_delete_removes_row_and_storage_and_blocks_unsafe_cases(
    tmp_path,
    monkeypatch,
):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'video-delete.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False)
    storage_root = tmp_path / "storage" / "videos"
    monkeypatch.setattr(videos, "STORAGE_ROOT", storage_root)

    delete_id = uuid4().hex
    missing_folder_id = uuid4().hex
    processing_id = uuid4().hex
    delete_folder = storage_root / delete_id
    (delete_folder / "frames").mkdir(parents=True)
    (delete_folder / "original.mp4").write_bytes(b"video")
    (delete_folder / "frames" / "000000.jpg").write_bytes(b"frame")
    (delete_folder / "metadata.json").write_text("{}", encoding="utf-8")
    processing_folder = storage_root / processing_id
    processing_folder.mkdir(parents=True)
    (processing_folder / "original.mp4").write_bytes(b"processing-video")

    with sessions() as db:
        db.add_all(
            [
                Video(id=delete_id, filename="delete.mp4", status="completed"),
                Video(
                    id=missing_folder_id,
                    filename="missing-files.mp4",
                    status="completed",
                ),
                Video(
                    id=processing_id,
                    filename="processing.mp4",
                    status="processing",
                ),
            ]
        )
        db.commit()

    with _client_for(sessions) as client:
        deleted = client.delete(f"/api/videos/{delete_id}")
        assert deleted.status_code == 204
        assert not delete_folder.exists()
        assert client.delete(f"/api/videos/{delete_id}").status_code == 404

        assert client.delete(f"/api/videos/{missing_folder_id}").status_code == 204
        processing = client.delete(f"/api/videos/{processing_id}")
        assert processing.status_code == 409
        assert processing_folder.exists()
        traversal = client.delete("/api/videos/%2E%2E%5Coutside")
        assert traversal.status_code == 422

    with sessions() as db:
        assert db.get(Video, delete_id) is None
        assert db.get(Video, missing_folder_id) is None
        assert db.get(Video, processing_id) is not None
    engine.dispose()


def test_progress_uses_live_clip_validation_and_requires_real_clip_approval(
    tmp_path,
    monkeypatch,
):
    from app.services.clip_validation import sha256_file

    fixtures = make_fixtures(tmp_path / "fixtures")
    storage_root = tmp_path / "storage" / "videos"
    upload_folder = storage_root / "fixture"
    upload_folder.mkdir(parents=True)
    source = upload_folder / "original.mp4"
    source.write_bytes(fixtures["static_pitch"].read_bytes())
    digest = sha256_file(source)
    metadata = {
        "mode": "strict",
        "manually_edited": False,
        "shots": [
            {
                "start_s": 0,
                "end_s": 6,
                "classification": "MAIN_CAMERA",
                "reason": None,
                "scores": {},
            }
        ]
    }
    (upload_folder / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
    config = json.loads(progress.PROGRESS_FILE.read_text(encoding="utf-8"))
    config["verified_real_clip_sha256"] = [digest]
    config_path = tmp_path / "progress.json"
    config_path.write_text(json.dumps(config), encoding="utf-8")
    monkeypatch.setattr(progress, "PROGRESS_FILE", config_path)
    monkeypatch.setattr(progress, "STORAGE_ROOT", storage_root)

    engine = create_engine(f"sqlite:///{tmp_path / 'progress.db'}")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine)
    with sessions() as db:
        db.add(
            Video(
                id="fixture",
                filename="fixture.mp4",
                status="completed",
                frame_count=6,
                duration_s=6,
                width=640,
                height=360,
            )
        )
        db.commit()
        result = progress.get_project_progress(db)
        week7 = next(week for week in result["weeks"] if week["week"] == 7)
        week8 = next(week for week in result["weeks"] if week["week"] == 8)
        assert week7["status"] == "done"
        assert week8["checks"]["passing_distinct_clip_count"] == 1
        assert week8["checks"]["verified_real_clip_count"] == 1
        assert week8["checks"]["need_real_clips"] == 4
        assert week8["status"] == "partial"

        metadata["mode"] = "auto"
        (upload_folder / "metadata.json").write_text(
            json.dumps(metadata), encoding="utf-8"
        )
        result = progress.get_project_progress(db)
        week8 = next(week for week in result["weeks"] if week["week"] == 8)
        assert week8["checks"]["passing_distinct_clip_count"] == 0

        metadata["mode"] = "strict"
        metadata["manually_edited"] = True
        (upload_folder / "metadata.json").write_text(
            json.dumps(metadata), encoding="utf-8"
        )
        result = progress.get_project_progress(db)
        week8 = next(week for week in result["weeks"] if week["week"] == 8)
        assert week8["checks"]["passing_distinct_clip_count"] == 0
    engine.dispose()
