from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".avi"}
MAX_UPLOAD_BYTES = 2 * 1024**3  # 2 GB for local use
STORAGE_ROOT = Path(__file__).resolve().parents[2] / "storage" / "videos"


def save_upload(upload: UploadFile) -> tuple[str, Path]:
    video_id, path, _ = save_upload_with_hash(upload)
    return video_id, path


def save_upload_with_hash(upload: UploadFile) -> tuple[str, Path, str]:
    """Save an uploaded video under storage/videos/<id>/original.<ext>.
    Returns (video_id, path, sha256). Raises ValueError for bad extensions or size."""
    suffix = Path(upload.filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file type: {suffix or 'none'}")

    video_id = uuid4().hex
    folder = STORAGE_ROOT / video_id
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"original{suffix}"

    written = 0
    digest = hashlib.sha256()
    with target.open("wb") as out:
        while chunk := upload.file.read(1024 * 1024):
            written += len(chunk)
            if written > MAX_UPLOAD_BYTES:
                out.close()
                shutil.rmtree(folder, ignore_errors=True)
                raise ValueError("File is larger than 2 GB")
            out.write(chunk)
            digest.update(chunk)
    return video_id, target, digest.hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
