import json
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import videos
from app.database import Base, get_db
from app.models import RoleOverride as RoleOverrideRecord, Video
from cv.pipeline import TrackingResult, run_tracking
from cv.player_tracker import PersonDetection, PlayerTracker
from cv.role_classifier import RoleClassifier


class FakeModel:
    def __init__(self):
        self.calls = []

    def track(self, frame, **kwargs):
        self.calls.append(kwargs)
        boxes = SimpleNamespace(
            xyxy=np.asarray([[10.0, 20.0, 50.0, 100.0]]),
            id=np.asarray([7]),
            conf=np.asarray([0.91]),
        )
        return [SimpleNamespace(boxes=boxes)]


def _write_video(path: Path, frame_count: int = 12) -> None:
    writer = cv2.VideoWriter(
        str(path),
        cv2.VideoWriter_fourcc(*"mp4v"),
        24.0,
        (640, 360),
    )
    assert writer.isOpened()
    for index in range(frame_count):
        frame = np.full((360, 640, 3), (30, 110, 30), dtype=np.uint8)
        cv2.circle(frame, (40 + index * 2, 60), 10, (0, 0, 220), -1)
        writer.write(frame)
    writer.release()


def test_tracker_loads_fallback_and_extracts_person_tracks(monkeypatch):
    calls = []
    model = FakeModel()

    def fake_yolo(weight):
        calls.append(weight)
        if weight == "first.pt":
            raise OSError("model unavailable")
        return model

    monkeypatch.setitem(
        sys.modules,
        "ultralytics",
        types.SimpleNamespace(YOLO=fake_yolo),
    )
    tracker = PlayerTracker(weights=("first.pt", "second.pt"))
    detections = tracker.track_frame(np.zeros((360, 640, 3), dtype=np.uint8))

    assert calls == ["first.pt", "second.pt"]
    assert detections == [
        PersonDetection(
            track_id=7,
            bbox=(10.0, 20.0, 50.0, 100.0),
            confidence=0.91,
            foot_point=(30.0, 100.0),
        )
    ]
    assert model.calls[0]["classes"] == [0]
    assert model.calls[0]["imgsz"] == 960
    assert model.calls[0]["conf"] == 0.35
    assert model.calls[0]["persist"] is True
    assert model.calls[0]["tracker"].endswith("bytetrack_cricket.yaml")


def test_role_classifier_assigns_zones_bowler_motion_and_smooths_labels():
    classifier = RoleClassifier(30.0, 640, 360)
    zone_detections = [
        PersonDetection(1, (310, 260, 330, 300), 0.9, (320, 300)),
        PersonDetection(2, (390, 120, 410, 160), 0.9, (400, 160)),
        PersonDetection(3, (310, 40, 330, 80), 0.9, (320, 80)),
        PersonDetection(4, (70, 140, 90, 180), 0.9, (80, 180)),
    ]
    roles = {
        player.track_id: player.role
        for player in classifier.update(zone_detections, frame_index=0)
    }
    assert roles == {
        1: "striker",
        2: "non_striker",
        3: "umpire",
        4: "fielder",
    }

    bowler_classifier = RoleClassifier(30.0, 640, 360)
    bowler = None
    for frame_index in range(8):
        x = 150 + frame_index * 32
        y = 130 + frame_index * 18
        bowler = bowler_classifier.update(
            [PersonDetection(9, (x - 10, y - 40, x + 10, y), 0.9, (x, y))],
            frame_index,
        )[0]
    assert bowler is not None
    assert bowler.speed_px_s > 160
    assert bowler.role == "bowler"

    stationary = RoleClassifier(30.0, 640, 360)
    player = PersonDetection(20, (310, 260, 330, 300), 0.9, (320, 300))
    for frame_index in range(4):
        stationary.update([player], frame_index)
    moved_once = PersonDetection(20, (310, 140, 330, 180), 0.9, (320, 180))
    assert stationary.update([moved_once], 4)[0].role == "striker"


def test_tracking_pipeline_exports_video_and_filtered_frame_json(tmp_path):
    source = tmp_path / "input.mp4"
    _write_video(source)
    model = FakeModel()
    tracker = PlayerTracker(model=model)

    result = run_tracking(
        source,
        tmp_path / "output",
        show_roi=True,
        save_json=True,
        frame_ranges=[(3, 8)],
        tracker=tracker,
    )

    assert result.annotated_video.is_file()
    assert result.json_path is not None and result.json_path.is_file()
    assert result.frames_processed == 6
    assert result.fps == 24.0
    assert (result.width, result.height) == (640, 360)
    payload = json.loads(result.json_path.read_text(encoding="utf-8"))
    assert payload["fps"] == 24.0
    assert payload["resolution"] == {"width": 640, "height": 360}
    assert [frame["frame_index"] for frame in payload["frames"]] == list(range(3, 9))
    assert payload["summary"]["coordinate_space"] == "image"
    assert any("less reliable" in warning for warning in payload["summary"]["warnings"])
    player = payload["frames"][0]["players"][0]
    assert {
        key: player[key]
        for key in ("track_id", "bbox", "confidence", "foot_point", "speed_px_s", "role")
    } == {
        "track_id": 7,
        "bbox": [10.0, 20.0, 50.0, 100.0],
        "confidence": 0.91,
        "foot_point": [30.0, 100.0],
        "speed_px_s": 0.0,
        "role": "other",
    }
    assert "hsv_histogram" not in player
    capture = cv2.VideoCapture(str(result.annotated_video))
    assert int(capture.get(cv2.CAP_PROP_FRAME_COUNT)) == 6
    assert int(capture.get(cv2.CAP_PROP_FRAME_WIDTH)) == 640
    assert int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT)) == 360
    capture.release()


def test_video_api_tracks_only_week7_main_camera_ranges(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'tracking.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False)
    storage_root = tmp_path / "storage" / "videos"
    video_id = "usable-clip"
    clip_folder = storage_root / video_id
    clip_folder.mkdir(parents=True)
    (clip_folder / "original.mp4").write_bytes(b"test clip")
    (clip_folder / "metadata.json").write_text(
        json.dumps(
            {
                "shots": [
                    {
                        "start_frame": 0,
                        "end_frame": 9,
                        "classification": "MAIN_CAMERA",
                    },
                    {
                        "start_frame": 10,
                        "end_frame": 19,
                        "classification": "REJECT",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    with sessions() as db:
        db.add(Video(id=video_id, status="completed"))
        db.commit()
    monkeypatch.setattr(videos, "SessionLocal", sessions)
    monkeypatch.setattr(videos, "STORAGE_ROOT", storage_root)

    from cv import pipeline

    observed = {}

    def fake_run_tracking(input_path, output_dir, **kwargs):
        observed["input_path"] = input_path
        observed["frame_ranges"] = kwargs["frame_ranges"]
        with sessions() as db:
            observed["processing_status"] = db.get(Video, video_id).tracking_status
        output_dir.mkdir(parents=True, exist_ok=True)
        video_path = output_dir / "clip_annotated.mp4"
        json_path = output_dir / "clip_tracks.json"
        video_path.write_bytes(b"annotated")
        json_path.write_text("{}", encoding="utf-8")
        return TrackingResult(video_path, json_path, 10, 30.0, 640, 360, 4)

    monkeypatch.setattr(pipeline, "run_tracking", fake_run_tracking)
    app = FastAPI()
    app.include_router(videos.router)

    def override_get_db():
        db = sessions()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        queued = client.post(f"/api/videos/{video_id}/track")
        assert queued.status_code == 202
        assert queued.json()["tracking_status"] == "pending"
        tracked = client.get(f"/api/videos/{video_id}").json()["tracking"]

        def failing_run_tracking(*args, **kwargs):
            raise RuntimeError("model weights unavailable")

        monkeypatch.setattr(pipeline, "run_tracking", failing_run_tracking)
        retried = client.post(f"/api/videos/{video_id}/track")
        assert retried.status_code == 202
        failed = client.get(f"/api/videos/{video_id}").json()["tracking"]

    assert observed["frame_ranges"] == [(0, 9)]
    assert observed["input_path"] == clip_folder / "original.mp4"
    assert observed["processing_status"] == "processing"
    assert tracked["status"] == "completed"
    assert tracked["error"] is None
    assert tracked["video_path"] == f"{video_id}/tracking/clip_annotated.mp4"
    assert tracked["json_path"] == f"{video_id}/tracking/clip_tracks.json"
    assert failed["status"] == "failed"
    assert failed["error"] == "model weights unavailable"
    engine.dispose()


def test_tracker_reset_clears_predictor_between_ranges():
    model = SimpleNamespace(predictor=SimpleNamespace(trackers=["stale"]))
    tracker = PlayerTracker(model=model)
    tracker.reset_tracker()
    assert model.predictor is None


def test_role_summary_has_confidence_reason_and_missing_role_warning():
    classifier = RoleClassifier(30.0, 640, 360)
    records = []
    for frame_index in range(8):
        records.append(
            {
                "frame_index": frame_index,
                "players": [
                    {
                        "track_id": 1,
                        "bbox": [70.0, 140.0, 110.0, 180.0],
                        "confidence": 0.8,
                        "foot_point": [90.0, 180.0],
                        "speed_px_s": 0.0,
                        "role": "fielder",
                    }
                ],
            }
        )
    tracks, summary = classifier.summarize_tracks(records, min_frames=5)
    assert len(tracks) == 1
    assert 0.0 <= tracks[0]["role_confidence"] <= 1.0
    assert tracks[0]["reason"]
    assert "No batter detected" in " ".join(summary["warnings"])
    assert "No bowler detected" in " ".join(summary["warnings"])


def test_tracking_file_route_override_and_summary(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'route.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False)
    storage_root = tmp_path / "storage" / "videos"
    video_id = "123456"
    tracking_dir = storage_root / video_id / "tracking"
    tracking_dir.mkdir(parents=True)
    (tracking_dir / "annotated.mp4").write_bytes(b"fake mp4")
    payload = {
        "tracks": [
            {
                "track_id": 7,
                "role": "fielder",
                "role_confidence": 0.6,
                "reason": "fielder heuristic",
                "frames_seen": 10,
                "role_source": "heuristic",
            }
        ],
        "summary": {
            "count": 1,
            "per_role_counts": {"fielder": 1},
            "batter_id": None,
            "bowler_id": None,
            "warnings": [],
        },
        "detection": {"model": "yolov8n.pt", "device": "cpu"},
        "stage_timings": {},
    }
    (tracking_dir / "123_tracks.json").write_text(json.dumps(payload), encoding="utf-8")
    with sessions() as db:
        db.add(
            Video(
                id=video_id,
                filename="real.mp4",
                status="completed",
                tracking_status="completed",
                tracking_video_path=f"{video_id}/tracking/annotated.mp4",
                tracking_json_path=f"{video_id}/tracking/123_tracks.json",
            )
        )
        db.commit()

    monkeypatch.setattr(videos, "STORAGE_ROOT", storage_root)
    monkeypatch.setattr(videos, "SessionLocal", sessions)
    app = FastAPI()
    app.include_router(videos.router)

    def override_get_db():
        db = sessions()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        video_response = client.get(f"/api/videos/{video_id}")
        assert video_response.status_code == 200
        body = video_response.json()
        assert body["annotated_video_url"].endswith("/tracking/annotated.mp4")
        assert body["tracks"][0]["role"] == "fielder"
        assert body["tracks_summary"]["count"] == 1

        mp4_response = client.get(f"/api/videos/{video_id}/tracking/annotated.mp4")
        assert mp4_response.status_code == 200
        assert mp4_response.headers["content-type"].startswith("video/mp4")
        assert client.get(f"/api/videos/{video_id}/tracking/missing.mp4").status_code == 404
        assert client.get(f"/api/videos/{video_id}/tracking/%2e%2e%2fsecret.mp4").status_code in {404, 422}

        override = client.patch(
            f"/api/videos/{video_id}/tracks/7/role",
            json={"role": "batter"},
        )
        assert override.status_code == 200
        assert override.json()["role_source"] == "manual"
        saved = json.loads((tracking_dir / "123_tracks.json").read_text(encoding="utf-8"))
        assert saved["tracks"][0]["role"] == "batter"
        assert saved["tracks"][0]["role_source"] == "manual"
        with sessions() as db:
            override_record = db.get(
                RoleOverrideRecord,
                {"video_id": video_id, "track_id": 7},
            )
            assert override_record.role == "batter"
    engine.dispose()
