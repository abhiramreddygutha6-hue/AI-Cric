from __future__ import annotations

import json
import cv2
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Video
from app.services.camera_filter import classify_shots
from app.services.clip_validation import validate_video_uploads
from app.services.frames import extract_frames
from app.services.shots import detect_shots
from app.services.video_storage import STORAGE_ROOT
from app.videos import external_status, router as video_router

router = APIRouter(tags=["progress"])
PROGRESS_FILE = Path(__file__).resolve().parents[2] / "progress.json"
PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = PROJECT_ROOT / "backend"
WEEK8_FILES = (
    BACKEND_ROOT / "cv" / "player_tracker.py",
    BACKEND_ROOT / "cv" / "role_classifier.py",
    BACKEND_ROOT / "cv" / "annotator.py",
    BACKEND_ROOT / "cv" / "pipeline.py",
    BACKEND_ROOT / "configs" / "bytetrack_cricket.yaml",
    PROJECT_ROOT / "scripts" / "run_week8.py",
)


def _load_manual_progress() -> tuple[list[dict], set[str], int]:
    try:
        config = json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Could not read project progress file: {exc}",
        ) from exc

    weeks = config.get("weeks")
    if not isinstance(weeks, list):
        raise HTTPException(status_code=500, detail="progress.json must contain a weeks array")
    if any(
        not isinstance(week, dict)
        or week.get("week") not in range(1, 7)
        or week.get("status") not in {"done", "partial", "missing"}
        or not week.get("deliverable")
        for week in weeks
    ):
        raise HTTPException(
            status_code=500,
            detail="Weeks 1-6 in progress.json require week, deliverable, and valid status fields",
        )

    hashes = config.get("verified_real_clip_sha256", [])
    if not isinstance(hashes, list) or any(
        not isinstance(value, str) or len(value) != 64 for value in hashes
    ):
        raise HTTPException(
            status_code=500,
            detail="verified_real_clip_sha256 must be a list of SHA-256 strings",
        )
    required = config.get("required_real_clips", 5)
    if not isinstance(required, int) or required < 1:
        raise HTTPException(
            status_code=500,
            detail="required_real_clips must be a positive integer",
        )
    return weeks, set(hashes), required


def _video_has_shot_metadata(video: Video) -> bool:
    metadata_path = STORAGE_ROOT / video.id / "metadata.json"
    if not metadata_path.is_file():
        return False
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return isinstance(metadata, dict) and isinstance(metadata.get("shots"), list)


def _is_strict_unedited_video(video: Video) -> bool:
    metadata_path = STORAGE_ROOT / video.id / "metadata.json"
    if not metadata_path.is_file():
        return False
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return False
    return (
        isinstance(metadata, dict)
        and metadata.get("mode") == "strict"
        and not metadata.get("manually_edited", False)
    )


def _week8_real_clip_check(video: Video) -> dict[str, object]:
    folder = STORAGE_ROOT / video.id / "tracking"
    annotated = folder / "annotated.mp4"
    json_paths = sorted(folder.glob("*_tracks.json"))
    tracks_path = json_paths[0] if json_paths else folder / "tracks.json"
    tracks_ok = tracks_path.is_file()
    summary_ok = False
    role_count_ok = False
    if tracks_ok:
        try:
            payload = json.loads(tracks_path.read_text(encoding="utf-8"))
            summary = payload.get("summary", {})
            summary_ok = isinstance(summary, dict) and "per_role_counts" in summary
            role_count_ok = isinstance(payload.get("tracks"), list) and bool(payload["tracks"])
        except (OSError, json.JSONDecodeError):
            pass
    h264_ok = False
    playable = annotated.is_file()
    if playable:
        capture = cv2.VideoCapture(str(annotated))
        if capture.isOpened():
            fourcc = int(capture.get(cv2.CAP_PROP_FOURCC))
            codec = "".join(chr((fourcc >> 8 * index) & 0xFF) for index in range(4)).lower()
            h264_ok = codec in {"avc1", "h264"}
        capture.release()
    complete = (
        external_status(video.status) == "completed"
        and video.tracking_status == "completed"
        and tracks_ok
        and summary_ok
        and role_count_ok
        and playable
        and h264_ok
    )
    return {
        "complete": complete,
        "tracks_json": tracks_ok,
        "role_summary": summary_ok,
        "annotated_mp4": playable,
        "h264": h264_ok,
    }


def get_project_progress(db: Session) -> dict:
    manual_weeks, verified_hashes, required_clips = _load_manual_progress()
    videos = db.query(Video).all()
    completed_with_frames = [
        video
        for video in videos
        if external_status(video.status) == "completed" and (video.frame_count or 0) > 0
    ]
    videos_with_metadata = [
        video for video in videos if _video_has_shot_metadata(video)
    ]
    upload_route_ready = any(
        route.path == "/api/videos" and "POST" in route.methods
        for route in video_router.routes
    )
    week7_ready = (
        upload_route_ready
        and callable(extract_frames)
        and callable(detect_shots)
        and callable(classify_shots)
    )
    week7_status = (
        "done"
        if week7_ready and completed_with_frames and videos_with_metadata
        else "partial"
        if week7_ready
        else "missing"
    )
    week7 = {
        "week": 7,
        "deliverable": "Video upload, shot detection, main-camera filtering, and frame extraction",
        "status": week7_status,
        "href": "/videos",
        "checks": {
            "upload_and_extraction_code": week7_ready,
            "upload_route": upload_route_ready,
            "completed_videos_with_frames": len(completed_with_frames),
            "videos_with_shot_metadata": len(videos_with_metadata),
        },
        "message": (
            "Upload and extraction code is available; process a clip to populate shot metadata."
            if not videos_with_metadata
            else "Shot metadata and extracted-frame results are available."
        ),
    }

    eligible_video_ids = {
        video.id
        for video in videos
        if external_status(video.status) == "completed"
        and _is_strict_unedited_video(video)
    }
    candidates = (
        validate_video_uploads(STORAGE_ROOT, eligible_video_ids)
        if STORAGE_ROOT.is_dir()
        else []
    )
    unique_passes = [
        row
        for row in candidates
        if row["status"] == "PASS" and not row["duplicate_of"]
    ]
    verified = [
        row for row in unique_passes if row["sha256"] in verified_hashes
    ]
    need_more = max(0, required_clips - len(verified))
    week8_code_ready = all(path.is_file() for path in WEEK8_FILES)
    week8_checks_ready = callable(detect_shots) and callable(classify_shots)
    week8_real_checks = [
        _week8_real_clip_check(video)
        for video in videos
        if external_status(video.status) == "completed"
    ]
    week8_complete = any(check["complete"] for check in week8_real_checks)
    yolo_complete = week8_complete
    bytetrack_complete = week8_complete
    roles_complete = week8_complete
    overlay_complete = week8_complete
    week8_status = (
        "missing"
        if not week8_code_ready or not week8_checks_ready
        else "done"
        if week8_complete
        else "partial"
    )
    week8 = {
        "week": 8,
        "deliverable": "Player detection and tracking, with a clean fixed-camera clip dataset",
        "status": week8_status,
        "href": "/videos",
        "checks": {
            "shot_detection": callable(detect_shots),
            "main_camera_filter": callable(classify_shots),
            "yolo_detection": yolo_complete,
            "bytetrack": bytetrack_complete,
            "roles": roles_complete,
            "overlay": overlay_complete,
            "real_clip_checks": week8_real_checks,
            "status_contract": all(
                external_status(value) == expected
                for value, expected in (
                    ("uploaded", "pending"),
                    ("ready", "completed"),
                    ("pending", "pending"),
                    ("processing", "processing"),
                    ("completed", "completed"),
                    ("failed", "failed"),
                )
            ),
            "passing_distinct_clip_count": len(unique_passes),
            "verified_real_clip_count": len(verified),
            "required_real_clip_count": required_clips,
            "need_real_clips": need_more,
            "passing_clips": [
                {
                    "filename": Path(row["filename"]).name,
                    "sha256": row["sha256"],
                    "main_camera_percent": row["main_camera_percent"],
                    "verified_real": row in verified,
                }
                for row in unique_passes
            ],
        },
        "message": (
            "A real clip has tracks.json, role summary and a playable H.264 annotated.mp4."
            if week8_complete
            else (
                f"Need a verified real clip with completed Week 8 tracking; "
                f"{need_more} manual clip verifications remain."
            )
        ),
    }
    return {
        "weeks": [*manual_weeks, week7, week8],
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/progress")
def project_progress(db: Session = Depends(get_db)):
    return get_project_progress(db)
