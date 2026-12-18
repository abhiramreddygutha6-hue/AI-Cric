import json
from types import SimpleNamespace

import numpy as np
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import videos
from app.database import Base, get_db
from app.models import Video
from cv.ball_tracker import BallDetection, BallObservation, BallTrajectoryTracker
from cv.delivery_analytics import analyze_deliveries
from cv.player_tracker import PersonDetection, PlayerTracker


def test_ball_trajectory_tracker_associates_detections_and_resets_after_gap():
    tracker = BallTrajectoryTracker(25.0, 640, 360)

    first = tracker.update(
        [BallDetection((10.0, 10.0, 14.0, 14.0), 0.8)],
        frame_index=0,
    )[0]
    second = tracker.update(
        [BallDetection((20.0, 10.0, 24.0, 14.0), 0.9)],
        frame_index=1,
    )[0]
    after_gap = tracker.update(
        [BallDetection((20.0, 10.0, 24.0, 14.0), 0.9)],
        frame_index=20,
    )[0]

    assert first.track_id == second.track_id
    assert second.speed_px_s == 250.0
    assert after_gap.track_id != second.track_id


def test_delivery_analytics_reports_candidate_bowling_batting_and_fielding_events():
    centers = [(50.0, 50.0), (80.0, 50.0), (110.0, 50.0), (110.0, 80.0), (110.0, 80.0)]
    speeds = [0.0, 900.0, 900.0, 900.0, 0.0]
    observations = [
        BallObservation(
            track_id=1,
            frame_index=index,
            center_px=center,
            bbox=(center[0] - 3, center[1] - 3, center[0] + 3, center[1] + 3),
            confidence=0.9,
            speed_px_s=speeds[index],
        )
        for index, center in enumerate(centers)
    ]
    frame_records = [
        {
            "frame_index": 0,
            "players": [
                {"track_id": 10, "role": "bowler", "bbox": [35, 35, 65, 65]},
            ],
        },
        {
            "frame_index": 2,
            "players": [
                {"track_id": 20, "role": "striker", "bbox": [100, 40, 130, 80]},
            ],
        },
        {
            "frame_index": 4,
            "players": [
                {"track_id": 30, "role": "fielder", "bbox": [100, 70, 130, 100]},
            ],
        },
    ]
    tracks = [
        {"track_id": 10, "role": "bowler"},
        {"track_id": 20, "role": "batter"},
        {"track_id": 30, "role": "fielder"},
    ]

    result = analyze_deliveries(
        observations,
        frame_records,
        tracks,
        fps=30.0,
        frame_width=640,
        frame_height=360,
    )

    assert result["status"] == "completed"
    assert result["delivery_count"] == 1
    delivery = result["deliveries"][0]
    assert delivery["peak_speed_px_s"] == 900.0
    assert {
        event["type"] for event in delivery["events"]
    } == {
        "release_window_candidate",
        "possible_bat_contact",
        "possible_fielding_interaction",
    }
    assert result["units"]["speed"] == "pixels/second"
    assert any("not calibrated" in warning for warning in result["warnings"])


def test_delivery_analytics_does_not_invent_deliveries_from_short_ball_tracks():
    observation = BallObservation(
        track_id=1,
        frame_index=0,
        center_px=(20.0, 20.0),
        bbox=(18.0, 18.0, 22.0, 22.0),
        confidence=0.8,
        speed_px_s=0.0,
    )

    result = analyze_deliveries(
        [observation],
        [],
        [],
        fps=25.0,
        frame_width=640,
        frame_height=360,
    )

    assert result["status"] == "insufficient_ball_detections"
    assert result["delivery_count"] == 0
    assert result["deliveries"] == []


def test_player_tracker_returns_person_tracks_and_low_confidence_ball_detections():
    class Model:
        def track(self, frame, **kwargs):
            self.kwargs = kwargs
            boxes = SimpleNamespace(
                xyxy=np.asarray([[10, 20, 50, 100], [100, 120, 110, 130]]),
                id=np.asarray([7, 8]),
                conf=np.asarray([0.91, 0.2]),
                cls=np.asarray([0, 32]),
            )
            return [SimpleNamespace(boxes=boxes)]

    model = Model()
    tracker = PlayerTracker(model=model)

    people, balls = tracker.track_frame_with_balls(
        np.zeros((360, 640, 3), dtype=np.uint8)
    )

    assert people == [
        PersonDetection(
            track_id=7,
            bbox=(10.0, 20.0, 50.0, 100.0),
            confidence=0.91,
            foot_point=(30.0, 100.0),
        )
    ]
    assert balls == [BallDetection((100.0, 120.0, 110.0, 130.0), 0.2)]
    assert model.kwargs["classes"] == [0, 32]
    assert model.kwargs["conf"] == 0.1


def test_video_api_exposes_delivery_analytics_from_tracking_json(tmp_path, monkeypatch):
    storage_root = tmp_path / "videos"
    tracking_dir = storage_root / "clip" / "tracking"
    tracking_dir.mkdir(parents=True)
    (tracking_dir / "clip_tracks.json").write_text(
        json.dumps(
            {
                "tracks": [],
                "summary": {},
                "delivery_analytics": {
                    "status": "completed",
                    "delivery_count": 1,
                    "deliveries": [{"index": 1, "events": []}],
                },
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(videos, "STORAGE_ROOT", storage_root)

    result = videos._serialize_video(
        Video(
            id="clip",
            status="completed",
            tracking_status="completed",
        )
    )

    assert result["delivery_analytics"]["status"] == "completed"
    assert result["delivery_analytics"]["delivery_count"] == 1


def test_per_video_deliveries_endpoint_returns_analytics_and_explicit_states(
    tmp_path,
    monkeypatch,
):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'deliveries.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False)
    storage_root = tmp_path / "videos"
    tracking_dir = storage_root / "tracked" / "tracking"
    tracking_dir.mkdir(parents=True)
    (tracking_dir / "tracked_tracks.json").write_text(
        json.dumps(
            {
                "delivery_analytics": {
                    "status": "completed",
                    "delivery_count": 1,
                    "deliveries": [{"index": 1, "events": []}],
                }
            }
        ),
        encoding="utf-8",
    )
    with sessions() as db:
        db.add_all(
            [
                Video(
                    id="tracked",
                    status="completed",
                    tracking_status="completed",
                ),
                Video(id="pending", status="completed"),
            ]
        )
        db.commit()
    monkeypatch.setattr(videos, "STORAGE_ROOT", storage_root)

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
        response = client.get("/api/videos/tracked/deliveries")
        pending = client.get("/api/videos/pending/deliveries")
        missing = client.get("/api/videos/missing/deliveries")

    assert response.status_code == 200
    assert response.json()["deliveries"][0]["index"] == 1
    assert pending.status_code == 409
    assert missing.status_code == 404
    engine.dispose()
