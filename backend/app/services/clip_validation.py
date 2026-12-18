from __future__ import annotations

import hashlib
from collections import Counter
from pathlib import Path

import cv2

from app.services.camera_filter import classify_shots
from app.services.frames import probe
from app.services.shots import detect_shots


VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".m4v"}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def validate_clip(path: Path, *, digest: str | None = None) -> dict:
    row = {
        "filename": str(path),
        "resolution": "",
        "fps": "",
        "duration_s": "",
        "sha256": digest or sha256_file(path),
        "duplicate_of": "",
        "shots": 0,
        "main_camera_percent": 0.0,
        "reject_reasons": "",
        "status": "FAIL",
        "error": "",
    }
    try:
        info = probe(path)
        shots = detect_shots(path)
        classifications = classify_shots(path, shots)
        row["resolution"] = f"{info.width}x{info.height}"
        row["fps"] = info.fps
        row["duration_s"] = round(info.duration_s, 3)
        row["shots"] = len(shots)
        shot_durations = [
            max(
                0.0,
                (
                    shots[index + 1].start_s
                    if index + 1 < len(shots)
                    else info.duration_s
                )
                - shot.start_s,
            )
            for index, shot in enumerate(shots)
        ]
        total_duration = sum(shot_durations)
        main_duration = sum(
            duration
            for result, duration in zip(classifications, shot_durations)
            if result.label == "main_camera"
        )
        row["main_camera_percent"] = (
            round(100 * main_duration / total_duration, 2)
            if total_duration
            else 0.0
        )
        reasons = Counter(
            result.label
            for result in classifications
            if result.label != "main_camera"
        )
        row["reject_reasons"] = "; ".join(
            f"{reason}:{count}" for reason, count in sorted(reasons.items())
        )
        if (
            row["main_camera_percent"] >= 90
            and len(shots) == 1
            and info.duration_s >= 3
            and info.width >= 640
            and info.height >= 360
        ):
            row["status"] = "PASS"
    except (OSError, ValueError, cv2.error) as exc:
        row["error"] = str(exc)
    return row


def validate_folder(folder: Path) -> list[dict]:
    videos = sorted(
        path
        for path in folder.rglob("*")
        if path.is_file() and path.suffix.lower() in VIDEO_EXTENSIONS
    )
    return _validate_paths(videos)


def validate_video_uploads(
    folder: Path,
    eligible_video_ids: set[str] | None = None,
) -> list[dict]:
    """Validate original uploaded files only, excluding annotated outputs."""
    videos = sorted(
        path
        for path in folder.rglob("original.*")
        if path.is_file()
        and path.suffix.lower() in VIDEO_EXTENSIONS
        and (eligible_video_ids is None or path.parent.name in eligible_video_ids)
    )
    return _validate_paths(videos)


def _validate_paths(videos: list[Path]) -> list[dict]:
    rows = []
    seen_hashes: dict[str, dict] = {}
    for path in videos:
        digest = sha256_file(path)
        if digest in seen_hashes:
            row = seen_hashes[digest].copy()
            row["filename"] = str(path)
            row["duplicate_of"] = seen_hashes[digest]["filename"]
        else:
            row = validate_clip(path, digest=digest)
            seen_hashes[digest] = row
        rows.append(row)
    return rows
