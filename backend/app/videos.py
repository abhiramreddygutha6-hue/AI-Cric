from __future__ import annotations

import json
import os
import shutil
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, Depends, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db, SessionLocal
from app.models import RoleOverride as RoleOverrideRecord, Video
from app.services.camera_filter import ShotClassification, classify_shots
from app.services.frames import extract_frames, probe
from app.services.shots import Shot, detect_shots
from app.services.video_storage import STORAGE_ROOT, save_upload_with_hash, sha256_file

router = APIRouter(prefix="/api/videos", tags=["videos"])
VideoMode = Literal["strict", "auto", "all"]
ShotLabel = Literal[
    "main_camera",
    "batter_view",
    "wide_field",
    "close_up",
    "crowd",
    "replay",
    "graphic",
    "moving_camera",
    "other",
]
SHOT_LABELS = {
    "main_camera",
    "batter_view",
    "wide_field",
    "close_up",
    "crowd",
    "replay",
    "graphic",
    "moving_camera",
    "other",
}
AUTO_EXCLUDED_LABELS = {"crowd", "graphic", "replay"}


class ShotUpdate(BaseModel):
    index: int = Field(ge=0)
    label: ShotLabel | None = None
    keep: bool | None = None


class ShotUpdates(BaseModel):
    shots: list[ShotUpdate]


class RoleOverride(BaseModel):
    role: Literal[
        "bowler",
        "batter",
        "wicketkeeper",
        "fielder",
        "umpire",
        "other",
        "umpire_or_unknown",
    ]


def _strict_camera_filter_enabled() -> bool:
    value = os.getenv("STRICT_CAMERA_FILTER", "true").strip().lower()
    if value in {"true", "1", "yes", "on"}:
        return True
    if value in {"false", "0", "no", "off"}:
        return False
    raise ValueError("STRICT_CAMERA_FILTER must be a boolean value")


def external_status(status: str) -> str:
    return {"uploaded": "pending", "ready": "completed"}.get(status, status)


def _filter_bypassed(mode: VideoMode) -> bool:
    return mode == "auto" and not _strict_camera_filter_enabled()


def _effective_mode(mode: VideoMode) -> VideoMode:
    if _filter_bypassed(mode):
        return "all"
    return mode


def _shot_label(shot: dict) -> str:
    label = shot.get("label")
    if isinstance(label, str) and label.lower() in SHOT_LABELS:
        return label.lower()
    reason_to_label = {
        "crowd": "crowd",
        "close_up": "close_up",
        "graphic_overlay": "graphic",
        "replay": "replay",
        "moving_camera": "moving_camera",
        "batter_view": "batter_view",
        "wide_field": "wide_field",
    }
    if shot.get("classification") == "MAIN_CAMERA":
        return "main_camera"
    return reason_to_label.get(shot.get("reason"), "other")


def _shot_is_kept(shot: dict, mode: VideoMode) -> bool:
    keep_override = shot.get("keep_override")
    if isinstance(keep_override, bool):
        return keep_override
    label = _shot_label(shot)
    if mode == "strict":
        return label == "main_camera"
    if mode == "auto":
        return label not in AUTO_EXCLUDED_LABELS
    return True


def _read_metadata(video_id: str) -> tuple[dict, str | None]:
    metadata_path = STORAGE_ROOT / video_id / "metadata.json"
    if not metadata_path.is_file():
        return {}, None
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {}, f"Could not read processing metadata: {exc}"
    if not isinstance(metadata, dict):
        return {}, "Processing metadata must be a JSON object."
    return metadata, None


def _serialize_video(video: Video) -> dict:
    metadata, metadata_error = _read_metadata(video.id)
    raw_shots = metadata.get("shots", [])
    if not isinstance(raw_shots, list):
        raw_shots = []
        metadata_error = metadata_error or "Processing metadata contains an invalid shots list."

    shots = []
    for shot in raw_shots:
        if not isinstance(shot, dict):
            continue
        label = _shot_label(shot)
        shots.append(
            {
                "start_frame": shot.get("start_frame"),
                "end_frame": shot.get("end_frame"),
                "start_s": shot.get("start_s"),
                "end_s": shot.get("end_s"),
                "label": label,
                "classification": shot.get("classification", shot.get("label", "REJECT")),
                "reason": shot.get("reason"),
                "scores": shot.get("scores", {}),
                "keep": shot.get("keep", True),
                "keep_override": shot.get("keep_override"),
            }
        )

    duration = video.duration_s or 0.0
    main_duration = sum(
        max(0.0, float(shot["end_s"] or 0) - float(shot["start_s"] or 0))
        for shot in shots
        if shot["label"] == "main_camera"
    )
    if duration <= 0 and shots:
        duration = max(float(shot["end_s"] or 0) for shot in shots)
    main_camera_percent = (
        round(100.0 * main_duration / duration, 1)
        if duration > 0
        else 0.0
    )

    try:
        kept_frame_count = max(0, int(metadata.get("kept_frame_count", 0)))
        rejected_frame_count = max(0, int(metadata.get("rejected_frame_count", 0)))
    except (TypeError, ValueError):
        kept_frame_count = 0
        rejected_frame_count = 0
        metadata_error = metadata_error or "Processing metadata contains invalid frame counts."

    frames_dir = STORAGE_ROOT / video.id / "frames"
    frame_files = (
        sorted(
            path
            for path in frames_dir.iterdir()
            if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png"}
        )
        if frames_dir.is_dir() and metadata
        else []
    )
    frame_urls = [
        f"/api/videos/{quote(video.id)}/frames/{quote(path.name)}"
        for path in frame_files
    ]
    metadata_frames = metadata.get("frames", [])
    frame_records_by_name = {
        record.get("filename"): record
        for record in metadata_frames
        if isinstance(record, dict) and isinstance(record.get("filename"), str)
    } if isinstance(metadata_frames, list) else {}
    frames = []
    for path, frame_url in zip(frame_files, frame_urls):
        record = frame_records_by_name.get(path.name, {})
        try:
            frame_index = int(record.get("frame_index", path.stem))
        except (TypeError, ValueError):
            frame_index = None
        frames.append(
            {
                "filename": path.name,
                "frame_index": frame_index,
                "shot_label": record.get("shot_label"),
                "url": frame_url,
            }
        )
    created_at = video.created_at.isoformat() if video.created_at else None
    if created_at is None:
        sources = sorted((STORAGE_ROOT / video.id).glob("original.*"))
        if sources:
            created_at = datetime.fromtimestamp(
                sources[0].stat().st_mtime,
                tz=timezone.utc,
            ).isoformat()
    metadata_error_text = metadata_error
    tracking_payload: dict = {}
    tracking_folder = STORAGE_ROOT / video.id / "tracking"
    annotated_path = tracking_folder / "annotated.mp4"
    track_json_paths = sorted(tracking_folder.glob("*_tracks.json"))
    track_json_path = (
        track_json_paths[0]
        if track_json_paths
        else (
            tracking_folder / "tracks.json"
            if (tracking_folder / "tracks.json").is_file()
            else None
        )
    )
    if track_json_path is not None and track_json_path.is_file():
        try:
            tracking_payload = json.loads(track_json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            tracking_payload = {}

    summary = tracking_payload.get("summary", {}) if isinstance(tracking_payload, dict) else {}
    tracks = tracking_payload.get("tracks", []) if isinstance(tracking_payload, dict) else []
    delivery_analytics = (
        tracking_payload.get("delivery_analytics", {})
        if isinstance(tracking_payload, dict)
        else {}
    )
    detection = tracking_payload.get("detection", {}) if isinstance(tracking_payload, dict) else {}
    stage_timings = tracking_payload.get("stage_timings", {}) if isinstance(tracking_payload, dict) else {}
    encoding = tracking_payload.get("encoding", {}) if isinstance(tracking_payload, dict) else {}

    tracking_status = video.tracking_status
    progress_path = tracking_folder / "progress.json"
    progress_payload = {}
    if progress_path.is_file():
        try:
            progress_payload = json.loads(progress_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            progress_payload = {}
    if tracking_status in {"pending", "processing"}:
        stage = progress_payload.get("stage", "Starting")
        percent = int(progress_payload.get("percent", 5))
    elif tracking_status == "completed":
        stage = "Complete"
        percent = 100
    elif tracking_status == "failed":
        stage = "Failed"
        percent = 0
    else:
        stage = "Not started"
        percent = 0

    if isinstance(summary, dict):
        tracks_summary = {
            "count": summary.get("count", len(tracks) if isinstance(tracks, list) else 0),
            "per_role_counts": summary.get("per_role_counts", {}),
            "batter_id": summary.get("batter_id"),
            "bowler_id": summary.get("bowler_id"),
            "warnings": summary.get("warnings", []),
            "unique_track_ids": summary.get("unique_track_ids"),
            "mean_frames_per_track": summary.get("mean_frames_per_track"),
            "median_frames_per_track": summary.get("median_frames_per_track"),
            "tracks_shorter_than_5": summary.get("tracks_shorter_than_5"),
            "id_switch_estimate": summary.get("id_switch_estimate"),
        }
    else:
        tracks_summary = {}

    per_track = [
        {
            "id": track.get("track_id"),
            "role": track.get("role"),
            "role_confidence": track.get("role_confidence"),
            "reason": track.get("reason"),
            "frames_seen": track.get("frames_seen"),
            "role_source": track.get("role_source", "heuristic"),
        }
        for track in tracks
        if isinstance(track, dict)
    ] if isinstance(tracks, list) else []

    return {
        "id": video.id,
        "filename": video.filename,
        "status": external_status(video.status),
        "error": video.error or metadata.get("error") or metadata_error_text,
        "duration": video.duration_s,
        "duration_s": video.duration_s,
        "fps": video.fps,
        "resolution": {"width": video.width, "height": video.height},
        "width": video.width,
        "height": video.height,
        "created_at": created_at,
        "shots": shots,
        "mode": metadata.get("mode", "auto"),
        "manually_edited": bool(metadata.get("manually_edited", False)),
        "filter_bypassed": bool(metadata.get("filter_bypassed", False)),
        "warning": metadata.get("warning"),
        "main_camera_percent": main_camera_percent,
        "kept_frame_count": kept_frame_count,
        "rejected_frame_count": rejected_frame_count,
        "reject_reasons": metadata.get("reject_reasons", {}),
        "frame_urls": frame_urls,
        "frames": frames,
        "metadata_available": bool(metadata) and metadata_error is None,
        "frame_count": video.frame_count,
        "retries": video.retries,
        "sha256": video.sha256,
        "duplicate_of": video.duplicate_of,
        "duplicate_warning": (
            f"Duplicate upload of video {video.duplicate_of} (same SHA-256)."
            if video.duplicate_of
            else None
        ),
        "tracking": {
            "status": video.tracking_status,
            "error": video.tracking_error,
            "video_path": video.tracking_video_path,
            "json_path": video.tracking_json_path,
            "stage": stage,
            "percent": percent,
            "stage_timings": stage_timings,
            "model": detection.get("model"),
            "device": detection.get("device"),
        },
        "annotated_video_url": (
            f"/api/videos/{quote(video.id)}/tracking/annotated.mp4"
            if annotated_path.is_file()
            else None
        ),
        "tracks_url": (
            f"/api/videos/{quote(video.id)}/tracking/{quote(track_json_path.name)}"
            if track_json_path is not None and track_json_path.is_file()
            else None
        ),
        "tracks_summary": tracks_summary,
        "tracks": per_track,
        "delivery_analytics": delivery_analytics,
        "tracking_stage_timings": stage_timings,
        "model_device": detection,
        "encoding": encoding,
    }


def recover_interrupted_jobs() -> None:
    with SessionLocal() as db:
        stuck = db.query(Video).filter(Video.status == "processing").all()
        for video in stuck:
            video.status = "failed"
            video.error = "Processing was interrupted by a server restart. Upload again to retry."
        tracking_stuck = (
            db.query(Video)
            .filter(Video.tracking_status.in_(("pending", "processing")))
            .all()
        )
        for video in tracking_stuck:
            video.tracking_status = "failed"
            video.tracking_error = (
                "Tracking was interrupted by a server restart. Start tracking again."
            )
        db.commit()


def _find_duplicate(db: Session, sha256: str) -> str | None:
    duplicate = db.query(Video).filter(Video.sha256 == sha256).first()
    if duplicate is not None:
        return duplicate.id

    match_id = None
    updated = False
    for existing in db.query(Video).filter(Video.sha256.is_(None)).all():
        sources = sorted((STORAGE_ROOT / existing.id).glob("original.*"))
        if not sources:
            continue
        existing.sha256 = sha256_file(sources[0])
        updated = True
        if existing.sha256 == sha256 and match_id is None:
            match_id = existing.id
    if updated:
        db.commit()
    return match_id


def _create_shot_records(path: Path, shots: list[Shot] | None = None) -> list[dict]:
    shots = shots if shots is not None else detect_shots(path)
    return [result.to_dict() for result in classify_shots(path, shots)]


def _has_frame_ranges(shots: list[dict]) -> bool:
    return all(
        isinstance(shot, dict)
        and isinstance(shot.get("start_frame"), int)
        and isinstance(shot.get("end_frame"), int)
        for shot in shots
    )


def _clear_extracted_frames(frames_dir: Path) -> None:
    frames_dir.mkdir(parents=True, exist_ok=True)
    for path in frames_dir.iterdir():
        if path.is_file() and path.suffix.lower() in {".jpg", ".jpeg", ".png"}:
            path.unlink()


def _process_video_job(video_id: str, mode: VideoMode, reuse_shots: bool) -> None:
    db = SessionLocal()
    try:
        video = db.get(Video, video_id)
        if video is None:
            return
        video.status = "processing"
        video.error = None
        db.commit()
        folder = STORAGE_ROOT / video_id
        sources = sorted(folder.glob("original.*"))
        if not sources:
            raise FileNotFoundError(f"Original video not found for {video_id}")
        source = sources[0]
        info = probe(source)
        video.fps, video.width, video.height = info.fps, info.width, info.height
        metadata, _ = _read_metadata(video_id)
        shot_records = metadata.get("shots", []) if reuse_shots else []
        detected_shots = None
        if not isinstance(shot_records, list) or not shot_records or not _has_frame_ranges(shot_records):
            detected_shots = detect_shots(source)
            shot_records = _create_shot_records(source, detected_shots)
        else:
            shot_records = [dict(shot) for shot in shot_records if isinstance(shot, dict)]
        if not shot_records:
            raise ValueError("Video is unreadable or contains zero frames.")

        decoded_frame_count = max(shot["end_frame"] for shot in shot_records) + 1
        info.frame_count = max(info.frame_count, decoded_frame_count)
        video.duration_s = (
            info.frame_count / info.fps if info.fps > 0 else info.duration_s
        )

        filter_bypassed = _filter_bypassed(mode)
        mode = _effective_mode(mode)
        selected_shots = []
        rejected_shots = []
        for shot in shot_records:
            label = _shot_label(shot)
            shot["label"] = label
            shot["classification"] = (
                "MAIN_CAMERA" if label == "main_camera" else "REJECT"
            )
            shot["keep"] = _shot_is_kept(shot, mode)
            (selected_shots if shot["keep"] else rejected_shots).append(shot)

        frame_ranges = [
            (shot["start_frame"], shot["end_frame"])
            for shot in selected_shots
        ]
        metadata.update(
            {
                "shots": shot_records,
                "mode": mode,
                "manually_edited": bool(metadata.get("manually_edited", False)),
                "filter_bypassed": filter_bypassed,
                "kept_frame_count": 0,
                "rejected_frame_count": sum(
                    shot["end_frame"] - shot["start_frame"] + 1
                    for shot in rejected_shots
                ),
                "kept_source_frame_count": sum(
                    shot["end_frame"] - shot["start_frame"] + 1
                    for shot in selected_shots
                ),
                "reject_reasons": dict(
                    Counter(shot["label"] for shot in rejected_shots)
                ),
                "frames": [],
                "warning": None,
            }
        )
        metadata_path = folder / "metadata.json"
        frames_dir = folder / "frames"
        _clear_extracted_frames(frames_dir)
        video.frame_count = (
            extract_frames(
                source,
                frames_dir,
                frame_ranges=frame_ranges,
            )
            if frame_ranges
            else 0
        )
        metadata["kept_frame_count"] = video.frame_count
        if not selected_shots:
            metadata["warning"] = (
                f"No shots were kept in {mode} mode. Try auto or all to include more footage."
            )
        elif video.frame_count == 0:
            metadata["warning"] = (
                "No sampled frames were extracted from the selected shots."
            )

        for frame_path in sorted(frames_dir.glob("*.jpg")):
            try:
                frame_index = int(frame_path.stem)
            except ValueError:
                continue
            shot = next(
                (
                    item
                    for item in selected_shots
                    if item["start_frame"] <= frame_index <= item["end_frame"]
                ),
                None,
            )
            metadata["frames"].append(
                {
                    "filename": frame_path.name,
                    "frame_index": frame_index,
                    "shot_label": shot["label"] if shot else "other",
                }
            )

        metadata.pop("error", None)
        metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
        video.status = "completed"
        video.error = None
        video.tracking_status = None
        video.tracking_error = None
        video.tracking_video_path = None
        video.tracking_json_path = None
    except Exception as exc:  # keep the job failure visible in the UI
        db.rollback()
        video = db.get(Video, video_id)
        if video is not None:
            video.status, video.error = "failed", str(exc)[:500]
    finally:
        db.commit()
        db.close()


def process_video(video_id: str, mode: VideoMode = "auto") -> None:
    _process_video_job(video_id, mode, reuse_shots=False)


def reprocess_video(video_id: str, mode: VideoMode) -> None:
    _process_video_job(video_id, mode, reuse_shots=True)


@router.post("", status_code=202)
def upload_video(file: UploadFile, background: BackgroundTasks,
                 mode: VideoMode = Form("auto"),
                 db: Session = Depends(get_db)):
    try:
        video_id, _, checksum = save_upload_with_hash(file)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    duplicate_of = _find_duplicate(db, checksum)
    requested_mode = mode
    mode = _effective_mode(requested_mode)
    db.add(
        Video(
            id=video_id,
            filename=file.filename,
            status="pending",
            sha256=checksum,
            duplicate_of=duplicate_of,
        )
    )
    db.commit()
    background.add_task(process_video, video_id, requested_mode)
    response = {
        "id": video_id,
        "status": "pending",
        "mode": mode,
        "duplicate": duplicate_of is not None,
        "duplicate_of": duplicate_of,
    }
    if duplicate_of is not None:
        response["warning"] = (
            f"Duplicate upload detected by SHA-256; content matches video {duplicate_of}."
        )
    return response


@router.post("/{video_id}/reprocess", status_code=202)
def queue_video_reprocessing(
    video_id: str,
    background: BackgroundTasks,
    mode: VideoMode = Query(...),
    db: Session = Depends(get_db),
):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    if external_status(video.status) in {"pending", "processing"}:
        raise HTTPException(status_code=409, detail="Video processing is already in progress")
    if not any((STORAGE_ROOT / video_id).glob("original.*")):
        raise HTTPException(status_code=409, detail="Original video file is missing")

    requested_mode = mode
    mode = _effective_mode(requested_mode)
    metadata, _ = _read_metadata(video_id)
    if metadata:
        metadata["mode"] = mode
        metadata["filter_bypassed"] = _filter_bypassed(requested_mode)
        (STORAGE_ROOT / video_id / "metadata.json").write_text(
            json.dumps(metadata, indent=2),
            encoding="utf-8",
        )
    video.status = "pending"
    video.error = None
    db.commit()
    background.add_task(reprocess_video, video_id, requested_mode)
    return {"id": video_id, "status": "pending", "mode": mode}


@router.patch("/{video_id}/shots", status_code=202)
def update_video_shots(
    video_id: str,
    updates: ShotUpdates,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    if external_status(video.status) in {"pending", "processing"}:
        raise HTTPException(status_code=409, detail="Video processing is already in progress")

    metadata, metadata_error = _read_metadata(video_id)
    if metadata_error:
        raise HTTPException(status_code=409, detail=metadata_error)
    shots = metadata.get("shots")
    if not isinstance(shots, list) or not shots:
        raise HTTPException(status_code=409, detail="Video shot metadata is unavailable")

    indices = [update.index for update in updates.shots]
    if len(indices) != len(set(indices)):
        raise HTTPException(status_code=422, detail="Shot update indices must be unique")
    for update in updates.shots:
        if update.index >= len(shots):
            raise HTTPException(status_code=422, detail=f"Shot index {update.index} is out of range")
        if update.label is None and update.keep is None:
            raise HTTPException(
                status_code=422,
                detail=f"Shot update {update.index} must include a label or keep value",
            )
        shot = shots[update.index]
        if not isinstance(shot, dict):
            raise HTTPException(status_code=409, detail="Shot metadata is invalid")
        if update.label is not None:
            shot.setdefault("original_label", _shot_label(shot))
            shot["label"] = update.label
            shot["classification"] = (
                "MAIN_CAMERA" if update.label == "main_camera" else "REJECT"
            )
        if update.keep is not None:
            shot["keep_override"] = update.keep

    metadata["manually_edited"] = True
    mode = metadata.get("mode", "auto")
    if mode not in {"strict", "auto", "all"}:
        mode = "auto"
    metadata_path = STORAGE_ROOT / video_id / "metadata.json"
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    video.status = "pending"
    video.error = None
    db.commit()
    background.add_task(reprocess_video, video_id, mode)
    return {
        "id": video_id,
        "status": "pending",
        "mode": mode,
        "manually_edited": True,
    }


def _safe_video_folder(video_id: str) -> Path:
    try:
        uuid.UUID(video_id)
    except (ValueError, AttributeError):
        if not (video_id.isascii() and video_id.isdigit()):
            raise HTTPException(
                status_code=422,
                detail="Video id must be a UUID or numeric id",
            )

    root = STORAGE_ROOT.resolve()
    folder = (STORAGE_ROOT / video_id).resolve()
    if folder == root or folder.parent != root or folder.name != video_id:
        raise HTTPException(status_code=400, detail="Video storage path is invalid")
    return folder


@router.delete("/{video_id}", status_code=204)
def delete_video(video_id: str, db: Session = Depends(get_db)):
    folder = _safe_video_folder(video_id)
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    if external_status(video.status) == "processing":
        raise HTTPException(
            status_code=409,
            detail="Video is processing and cannot be deleted yet. Try again when processing finishes.",
        )

    if folder.exists():
        try:
            shutil.rmtree(folder)
        except OSError as exc:
            raise HTTPException(
                status_code=500,
                detail=f"Could not remove video storage files: {exc}",
            ) from exc
    db.query(RoleOverrideRecord).filter(
        RoleOverrideRecord.video_id == video_id
    ).delete(synchronize_session=False)
    db.delete(video)
    db.commit()
    return Response(status_code=204)


def process_tracking_job(video_id: str, frame_ranges: list[tuple[int, int]]) -> None:
    db = SessionLocal()
    try:
        video = db.get(Video, video_id)
        if video is None:
            return
        video.tracking_status = "processing"
        video.tracking_error = None
        db.commit()

        from cv.pipeline import run_tracking

        folder = STORAGE_ROOT / video_id
        sources = sorted(folder.glob("original.*"))
        if not sources:
            raise FileNotFoundError(f"Original video not found for {video_id}")
        progress_path = folder / "tracking" / "progress.json"
        progress_path.parent.mkdir(parents=True, exist_ok=True)
        role_overrides = {
            int(record.track_id): record.role
            for record in db.query(RoleOverrideRecord)
            .filter(RoleOverrideRecord.video_id == video_id)
            .all()
        }
        metadata, metadata_error = _read_metadata(video_id)
        if metadata_error:
            raise RuntimeError(metadata_error)
        calibration = metadata.get("calibration") or metadata.get("role_assignment") or metadata
        if not isinstance(calibration, dict):
            raise RuntimeError("Video calibration metadata must be an object.")
        progress_path.write_text(
            json.dumps({"stage": "Detection", "percent": 10}),
            encoding="utf-8",
        )
        result = run_tracking(
            sources[0],
            folder / "tracking",
            save_json=True,
            frame_ranges=frame_ranges,
            role_overrides=role_overrides,
            pitch_corners=calibration.get("pitch_corners"),
            homography=calibration.get("homography"),
            playing_area=calibration.get("playing_area"),
            striker_end=calibration.get("striker_end"),
            bowler_end=calibration.get("bowler_end"),
        )
        progress_path.write_text(
            json.dumps({"stage": "Complete", "percent": 100}),
            encoding="utf-8",
        )
        video.tracking_status = "completed"
        video.tracking_error = None
        video.tracking_video_path = result.annotated_video.relative_to(
            STORAGE_ROOT
        ).as_posix()
        video.tracking_json_path = (
            result.json_path.relative_to(STORAGE_ROOT).as_posix()
            if result.json_path is not None
            else None
        )
    except Exception as exc:
        db.rollback()
        video = db.get(Video, video_id)
        if video is not None:
            video.tracking_status = "failed"
            video.tracking_error = str(exc)[:500]
    finally:
        db.commit()
        db.close()


@router.post("/{video_id}/track", status_code=202)
def queue_video_tracking(
    video_id: str,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    if external_status(video.status) != "completed":
        raise HTTPException(
            status_code=409,
            detail="Video preprocessing must complete before tracking can start",
        )
    if video.tracking_status in {"pending", "processing"}:
        raise HTTPException(status_code=409, detail="Tracking is already in progress")

    metadata_path = STORAGE_ROOT / video_id / "metadata.json"
    if not metadata_path.is_file():
        raise HTTPException(status_code=409, detail="Video preprocessing metadata is missing")
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(
            status_code=409,
            detail=f"Video preprocessing metadata could not be read: {exc}",
        ) from exc

    shots = metadata.get("shots", [])
    if metadata.get("filter_bypassed") or metadata.get("mode") == "all":
        frame_ranges = [
            (int(shot["start_frame"]), int(shot["end_frame"]))
            for shot in shots
        ]
    else:
        frame_ranges = [
            (int(shot["start_frame"]), int(shot["end_frame"]))
            for shot in shots
            if shot.get("classification") == "MAIN_CAMERA"
        ]
    if not frame_ranges:
        raise HTTPException(
            status_code=409,
            detail=(
                "No main-camera shots are available for tracking. Reprocess in strict "
                "mode or manually label a usable shot as main camera."
            ),
        )

    video.tracking_status = "pending"
    video.tracking_error = None
    video.tracking_video_path = None
    video.tracking_json_path = None
    db.commit()
    background.add_task(process_tracking_job, video_id, frame_ranges)
    return {"id": video_id, "tracking_status": "pending"}


@router.get("/{video_id}")
def get_video(video_id: str, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    return _serialize_video(video)


@router.get("/{video_id}/deliveries")
def get_video_deliveries(video_id: str, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    if video.tracking_status != "completed":
        raise HTTPException(
            status_code=409,
            detail="Player and ball tracking must complete before delivery analysis is available",
        )
    analytics = _serialize_video(video).get("delivery_analytics")
    if not isinstance(analytics, dict) or not analytics:
        raise HTTPException(
            status_code=409,
            detail="Delivery analytics are unavailable for this tracking result; run tracking again",
        )
    return analytics


@router.get("")
def list_videos(db: Session = Depends(get_db)):
    return [_serialize_video(video) for video in reversed(db.query(Video).all())]


@router.get("/{video_id}/frames/{frame_name}")
def video_frame(video_id: str, frame_name: str):
    if (
        Path(video_id).name != video_id
        or "/" in video_id
        or "\\" in video_id
        or Path(frame_name).name != frame_name
        or "/" in frame_name
        or "\\" in frame_name
        or Path(frame_name).suffix.lower() not in {".jpg", ".jpeg", ".png"}
    ):
        raise HTTPException(status_code=404, detail="Frame not found")
    frame_path = STORAGE_ROOT / video_id / "frames" / frame_name
    if not frame_path.is_file():
        raise HTTPException(status_code=404, detail="Frame not found")
    return FileResponse(frame_path)


@router.get("/{video_id}/tracking/{filename}")
def tracking_file(video_id: str, filename: str):
    folder = _safe_video_folder(video_id)
    if (
        Path(filename).name != filename
        or "/" in filename
        or "\\" in filename
        or not filename
    ):
        raise HTTPException(status_code=404, detail="Tracking file not found")
    if not (filename.endswith(".mp4") or filename.endswith(".json")):
        raise HTTPException(status_code=404, detail="Tracking file not found")

    tracking_folder = (folder / "tracking").resolve()
    file_path = (tracking_folder / filename).resolve()
    try:
        file_path.relative_to(tracking_folder)
    except ValueError:
        raise HTTPException(status_code=404, detail="Tracking file not found")
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Tracking file not found")

    media_type = "video/mp4" if filename.endswith(".mp4") else "application/json"
    return FileResponse(file_path, media_type=media_type)


@router.patch("/{video_id}/tracks/{track_id}/role")
def override_track_role(
    video_id: str,
    track_id: int,
    override: RoleOverride,
    db: Session = Depends(get_db),
):
    folder = _safe_video_folder(video_id)
    tracking_folder = folder / "tracking"
    track_files = sorted(tracking_folder.glob("*_tracks.json"))
    track_path = track_files[0] if track_files else tracking_folder / "tracks.json"
    if not track_path.is_file():
        raise HTTPException(status_code=404, detail="Tracking data not found")
    try:
        payload = json.loads(track_path.read_text(encoding="utf-8"))
        tracks = payload["tracks"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        raise HTTPException(status_code=409, detail="Tracking data is invalid")

    matched = None
    for track in tracks:
        if isinstance(track, dict) and int(track.get("track_id", -1)) == track_id:
            matched = track
            break
    if matched is None:
        raise HTTPException(status_code=404, detail="Track not found")

    role = "umpire" if override.role == "umpire_or_unknown" else override.role
    record = db.get(RoleOverrideRecord, {"video_id": video_id, "track_id": track_id})
    if record is None:
        db.add(
            RoleOverrideRecord(
                video_id=video_id,
                track_id=track_id,
                role=role,
            )
        )
    else:
        record.role = role
    matched["role"] = role
    matched["role_confidence"] = 1.0
    matched["reason"] = "Manually corrected in the video details page"
    matched["role_source"] = "manual"
    for frame in payload.get("frames", []):
        if not isinstance(frame, dict):
            continue
        for player in frame.get("players", []):
            if isinstance(player, dict) and int(player.get("track_id", -1)) == track_id:
                player["role"] = role
                player["role_source"] = "manual"

    counts = dict(Counter(str(track["role"]) for track in tracks))
    summary = payload.setdefault("summary", {})
    summary["per_role_counts"] = counts
    batter = next(
        (
            int(track["track_id"])
            for track in tracks
            if track.get("role") == "batter"
        ),
        None,
    )
    bowler = next(
        (
            int(track["track_id"])
            for track in tracks
            if track.get("role") == "bowler"
        ),
        None,
    )
    summary["batter_id"] = batter
    summary["bowler_id"] = bowler
    warnings = summary.setdefault("warnings", [])
    if not batter:
        warnings.append("No batter detected with reasonable confidence.")
    if not bowler:
        warnings.append("No bowler detected with reasonable confidence.")
    db.commit()
    track_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return matched


@router.post("/{video_id}/tracking/render")
def render_tracking_video(
    video_id: str,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    if external_status(video.status) != "completed":
        raise HTTPException(status_code=409, detail="Video preprocessing must complete before rendering")

    folder = _safe_video_folder(video_id)
    metadata_path = folder / "metadata.json"
    if not metadata_path.is_file():
        raise HTTPException(status_code=409, detail="Video preprocessing metadata is missing")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    shots = metadata.get("shots", [])
    if metadata.get("filter_bypassed") or metadata.get("mode") == "all":
        frame_ranges = [
            (int(shot["start_frame"]), int(shot["end_frame"]))
            for shot in shots
            if isinstance(shot, dict)
        ]
    else:
        frame_ranges = [
            (int(shot["start_frame"]), int(shot["end_frame"]))
            for shot in shots
            if isinstance(shot, dict) and shot.get("classification") == "MAIN_CAMERA"
        ]
    if not frame_ranges:
        raise HTTPException(status_code=409, detail="No frame ranges are available for rendering")

    video.tracking_status = "pending"
    video.tracking_error = None
    db.commit()
    background.add_task(process_tracking_job, video_id, frame_ranges)
    return {"id": video_id, "tracking_status": "pending"}


@router.get("/{video_id}/thumbnail")
def video_thumbnail(video_id: str):
    frames = STORAGE_ROOT / video_id / "frames"
    files = sorted(frames.glob("*.jpg")) or sorted(frames.glob("*.png"))
    if not files:
        raise HTTPException(status_code=404, detail="No frames yet")
    return FileResponse(files[len(files) // 2])


@router.get("/{video_id}/source")
def video_source(video_id: str):
    folder = _safe_video_folder(video_id)
    sources = sorted(folder.glob("original.*"))
    if not sources:
        raise HTTPException(status_code=404, detail="Original video file not found")
    source = sources[0]
    ext = source.suffix.lower()
    media_type = {
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".mov": "video/quicktime",
        ".mkv": "video/x-matroska",
        ".avi": "video/x-msvideo",
    }.get(ext, "application/octet-stream")
    return FileResponse(source, media_type=media_type)
