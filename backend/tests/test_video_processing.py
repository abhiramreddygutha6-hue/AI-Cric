import json
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from app import videos
from app.database import Base, get_db
from app.models import Video
from app.services import video_storage
from app.services.camera_filter import classify_shots
from app.services.frames import extract_frames
from app.services.shots import detect_shots
from make_fixtures import make_fixtures
from validate_clips import validate_clip, validate_folder, write_csv


def test_synthetic_fixtures_cover_cut_filter_and_replay_cases(tmp_path):
    fixtures = make_fixtures(tmp_path)

    clean_shots = detect_shots(fixtures["static_pitch"])
    clean_classes = classify_shots(fixtures["static_pitch"], clean_shots)
    assert len(clean_shots) == 1
    assert [result.label for result in clean_classes] == ["main_camera"]
    assert [result.classification for result in clean_classes] == ["MAIN_CAMERA"]

    cut_shots = detect_shots(fixtures["cut_to_crowd"])
    assert [shot.start_frame for shot in cut_shots] == [0, 30]
    cut_classes = classify_shots(fixtures["cut_to_crowd"], cut_shots)
    assert [result.label for result in cut_classes] == ["main_camera", "crowd"]
    assert cut_classes[0].classification == "MAIN_CAMERA"
    assert cut_classes[1].reason == "crowd"

    for name, label, reason in (
        ("graphic_overlay", "graphic", "graphic_overlay"),
        ("close_up", "close_up", "close_up"),
        ("crowd", "crowd", "crowd"),
    ):
        shots = detect_shots(fixtures[name])
        classifications = classify_shots(fixtures[name], shots)
        assert len(classifications) == 1
        assert classifications[0].label == label
        assert classifications[0].reason == reason

    replay_shots = detect_shots(fixtures["replay"])
    replay_results = classify_shots(fixtures["replay"], replay_shots)
    assert len(replay_shots) == 3
    assert replay_results[-1].label == "replay"
    assert replay_results[-1].reason == "replay"
    slow_motion_shots = detect_shots(fixtures["slow_motion"])
    slow_motion_result = classify_shots(fixtures["slow_motion"], slow_motion_shots)[0]
    assert slow_motion_result.label == "replay"
    assert slow_motion_result.reason == "replay"

    dissolve_shots = detect_shots(fixtures["dissolve"])
    assert len(dissolve_shots) == 2
    assert 30 <= dissolve_shots[1].start_frame <= 39


def test_frame_extraction_keeps_only_main_camera_ranges(tmp_path):
    fixture = make_fixtures(tmp_path / "clips")["cut_to_crowd"]
    shots = detect_shots(fixture)
    results = classify_shots(fixture, shots)
    main_ranges = [
        (result.shot.start_frame, result.shot.end_frame)
        for result in results
        if result.classification == "MAIN_CAMERA"
    ]

    written = extract_frames(fixture, tmp_path / "frames", frame_ranges=main_ranges)

    frame_indices = [
        int(path.stem)
        for path in (tmp_path / "frames").glob("*.jpg")
    ]
    assert written == 6
    assert frame_indices
    assert max(frame_indices) < 30


def test_fastapi_upload_status_metadata_failure_and_deduplication(tmp_path, monkeypatch):
    monkeypatch.delenv("STRICT_CAMERA_FILTER", raising=False)
    fixtures = make_fixtures(tmp_path / "clips")
    database_engine = create_engine(
        f"sqlite:///{tmp_path / 'videos.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(database_engine)
    sessions = sessionmaker(bind=database_engine, autoflush=False)
    storage_root = tmp_path / "storage" / "videos"
    monkeypatch.setattr(videos, "SessionLocal", sessions)
    monkeypatch.setattr(videos, "STORAGE_ROOT", storage_root)
    monkeypatch.setattr(video_storage, "STORAGE_ROOT", storage_root)

    app = FastAPI()
    app.include_router(videos.router)

    def override_get_db():
        db = sessions()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    observed_processing: list[bool] = []
    actual_classifier = videos.classify_shots

    def record_processing(path, shots):
        with sessions() as db:
            observed_processing.append(
                db.query(Video).filter(Video.status == "processing").count() == 1
            )
        return actual_classifier(path, shots)

    monkeypatch.setattr(videos, "classify_shots", record_processing)

    with TestClient(app) as client:
        clean_clip = fixtures["cut_to_crowd"]
        with clean_clip.open("rb") as source:
            response = client.post(
                "/api/videos",
                files={"file": (clean_clip.name, source, "video/mp4")},
            )
        assert response.status_code == 202
        uploaded = response.json()
        assert uploaded["status"] == "pending"
        assert uploaded["mode"] == "auto"
        assert uploaded["duplicate"] is False

        completed = client.get(f"/api/videos/{uploaded['id']}").json()
        assert completed["status"] == "completed", completed
        assert completed["mode"] == "auto"
        assert completed["filter_bypassed"] is False
        assert completed["kept_frame_count"] == 6
        assert completed["rejected_frame_count"] == 30
        assert completed["reject_reasons"] == {"crowd": 1}
        assert [shot["label"] for shot in completed["shots"]] == [
            "main_camera",
            "crowd",
        ]
        assert {frame["shot_label"] for frame in completed["frames"]} == {
            "main_camera"
        }
        assert any(
            result["classification"] == "MAIN_CAMERA"
            for result in completed["shots"]
        )
        frame_dir = storage_root / uploaded["id"] / "frames"
        assert all(
            int(frame.stem) < 30
            for frame in frame_dir.glob("*.jpg")
        )
        assert (storage_root / uploaded["id"] / "metadata.json").is_file()

        with clean_clip.open("rb") as source:
            duplicate_response = client.post(
                "/api/videos",
                files={"file": (clean_clip.name, source, "video/mp4")},
            )
        duplicate = duplicate_response.json()
        assert duplicate["duplicate"] is True
        assert duplicate["duplicate_of"] == uploaded["id"]
        assert "SHA-256" in duplicate["warning"]

        with clean_clip.open("rb") as source:
            all_response = client.post(
                "/api/videos",
                data={"mode": "all"},
                files={"file": (clean_clip.name, source, "video/mp4")},
            )
        all_video = client.get(
            f"/api/videos/{all_response.json()['id']}"
        ).json()
        assert all_video["status"] == "completed"
        assert all_video["mode"] == "all"
        assert all_video["filter_bypassed"] is False
        assert all_video["kept_frame_count"] == 12
        assert {frame["shot_label"] for frame in all_video["frames"]} == {
            "main_camera",
            "crowd",
        }

        reprocess_response = client.post(
            f"/api/videos/{all_video['id']}/reprocess?mode=strict"
        )
        assert reprocess_response.status_code == 202
        strict_video = client.get(
            f"/api/videos/{all_video['id']}"
        ).json()
        assert strict_video["mode"] == "strict"
        assert strict_video["kept_frame_count"] == 6

        edit_response = client.patch(
            f"/api/videos/{all_video['id']}/shots",
            json={
                "shots": [
                    {"index": 0, "keep": False},
                    {"index": 1, "label": "wide_field", "keep": True},
                ]
            },
        )
        assert edit_response.status_code == 202
        edited_video = client.get(
            f"/api/videos/{all_video['id']}"
        ).json()
        assert edited_video["manually_edited"] is True
        assert edited_video["shots"][1]["label"] == "wide_field"
        assert edited_video["kept_frame_count"] == 6
        assert {frame["shot_label"] for frame in edited_video["frames"]} == {
            "wide_field"
        }
        edited_folder = storage_root / all_video["id"]
        delete_response = client.delete(f"/api/videos/{all_video['id']}")
        assert delete_response.status_code == 204
        assert not edited_folder.exists()
        assert client.get(f"/api/videos/{all_video['id']}").status_code == 404

        unusable_clip = fixtures["crowd"]
        with unusable_clip.open("rb") as source:
            no_shot_response = client.post(
                "/api/videos",
                data={"mode": "strict"},
                files={"file": (unusable_clip.name, source, "video/mp4")},
            )
        no_shots_kept = client.get(
            f"/api/videos/{no_shot_response.json()['id']}"
        ).json()
        assert no_shots_kept["status"] == "completed"
        assert no_shots_kept["mode"] == "strict"
        assert no_shots_kept["kept_frame_count"] == 0
        assert "Try auto or all" in no_shots_kept["warning"]

        with unusable_clip.open("rb") as source:
            failed_response = client.post(
                "/api/videos",
                data={"mode": "all"},
                files={"file": (unusable_clip.name, source, "video/mp4")},
            )
        failed = client.get(f"/api/videos/{failed_response.json()['id']}").json()
        assert failed["status"] == "completed"
        assert failed["shots"]
        assert all(shot["label"] == "crowd" for shot in failed["shots"])
        assert all(shot["scores"] for shot in failed["shots"])
        assert failed["reject_reasons"] == {}
        failed_metadata = json.loads(
            (storage_root / failed["id"] / "metadata.json").read_text(
                encoding="utf-8"
            )
        )
        assert failed_metadata["shots"][0]["reason"] == failed["shots"][0]["reason"]
        assert failed_metadata["shots"][0]["scores"] == failed["shots"][0]["scores"]
        assert all(observed_processing)

        monkeypatch.setenv("STRICT_CAMERA_FILTER", "false")
        with unusable_clip.open("rb") as source:
            bypass_response = client.post(
                "/api/videos",
                data={"mode": "auto"},
                files={"file": (unusable_clip.name, source, "video/mp4")},
            )
        bypassed = client.get(
            f"/api/videos/{bypass_response.json()['id']}"
        ).json()
        assert bypassed["status"] == "completed"
        assert bypassed["filter_bypassed"] is True
        assert bypassed["mode"] == "all"
        assert bypassed["kept_frame_count"] == 6
        assert bypassed["rejected_frame_count"] == 0
        assert all(shot["label"] == "crowd" for shot in bypassed["shots"])
        assert len(list((storage_root / bypassed["id"] / "frames").glob("*.jpg"))) == 6

    database_engine.dispose()


def test_clip_validator_reports_pass_criteria_and_csv(tmp_path, monkeypatch):
    from app.services import clip_validation

    clips_dir = tmp_path / "clips"
    fixtures = make_fixtures(clips_dir)
    fixture = fixtures["static_pitch"]
    duplicate = clips_dir / "static_pitch_copy.mp4"
    duplicate.write_bytes(fixture.read_bytes())

    original_detect_shots = clip_validation.detect_shots
    detected_paths = []

    def count_detection(path):
        detected_paths.append(path)
        return original_detect_shots(path)

    monkeypatch.setattr(clip_validation, "detect_shots", count_detection)
    result = validate_clip(fixture)
    rows = validate_folder(clips_dir)
    duplicate_result = next(
        row for row in rows if Path(row["filename"]).name == duplicate.name
    )
    report = tmp_path / "report.csv"
    write_csv(rows, report)

    assert result["status"] == "PASS"
    assert result["resolution"] == "640x360"
    assert result["shots"] == 1
    assert result["main_camera_percent"] >= 90
    assert duplicate_result["duplicate_of"] == str(fixture)
    assert duplicate_result["status"] == result["status"]
    assert duplicate_result["main_camera_percent"] == result["main_camera_percent"]
    assert len(detected_paths) == len(fixtures) + 1
    assert report.is_file()
    assert "sha256" in report.read_text(encoding="utf-8").splitlines()[0]
