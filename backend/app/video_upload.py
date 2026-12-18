from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.database import get_db, SessionLocal
from app.models import Video
from app.services.frames import extract_frames, probe
from app.services.video_storage import STORAGE_ROOT, save_upload

router = APIRouter(prefix="/api/video-uploads", tags=["videos"])


def process_video(video_id: str) -> None:
    db = SessionLocal()
    try:
        video = db.get(Video, video_id)
        if video is None:
            return
        video.status = "processing"
        db.commit()
        folder = STORAGE_ROOT / video_id
        source = next(folder.glob("original.*"))
        info = probe(source)
        video.fps, video.duration_s = info.fps, info.duration_s
        video.width, video.height = info.width, info.height
        video.frame_count = extract_frames(source, folder / "frames")
        video.status = "ready"
        video.error = None
    except Exception as exc:  # keep the job failure visible in the UI
        db.rollback()
        video = db.get(Video, video_id)
        if video is not None:
            video.status, video.error = "failed", str(exc)[:500]
    finally:
        db.commit()
        db.close()


@router.post("", status_code=202)
def upload_video(file: UploadFile, background: BackgroundTasks,
                 db: Session = Depends(get_db)):
    try:
        video_id, _ = save_upload(file)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    db.add(Video(id=video_id, filename=file.filename, status="uploaded"))
    db.commit()
    background.add_task(process_video, video_id)
    return {"id": video_id, "status": "uploaded"}


@router.get("/{video_id}")
def get_video(video_id: str, db: Session = Depends(get_db)):
    video = db.get(Video, video_id)
    if video is None:
        raise HTTPException(status_code=404, detail="Video not found")
    return {
        "id": video.id, "filename": video.filename, "status": video.status,
        "fps": video.fps, "duration_s": video.duration_s,
        "width": video.width, "height": video.height,
        "frame_count": video.frame_count, "error": video.error,
    }
