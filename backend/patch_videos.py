p = "app/videos.py"
s = open(p, encoding="utf-8").read()
if "def list_videos" in s:
    raise SystemExit("already patched")
open(p + ".bak", "w", encoding="utf-8").write(s)
s = s.replace("from sqlalchemy.orm import Session",
              "from fastapi.responses import FileResponse\nfrom sqlalchemy.orm import Session", 1)
s = s.rstrip() + '''


def _serialize(video):
    return {
        "id": video.id, "filename": video.filename, "status": video.status,
        "fps": video.fps, "duration_s": video.duration_s,
        "width": video.width, "height": video.height,
        "frame_count": video.frame_count, "error": video.error,
    }


@router.get("")
def list_videos(db: Session = Depends(get_db)):
    return [_serialize(v) for v in reversed(db.query(Video).all())]


@router.get("/{video_id}/thumbnail")
def video_thumbnail(video_id: str):
    frames = STORAGE_ROOT / video_id / "frames"
    files = sorted(frames.glob("*.jpg")) or sorted(frames.glob("*.png"))
    if not files:
        raise HTTPException(status_code=404, detail="No frames yet")
    return FileResponse(files[len(files) // 2])
'''
open(p, "w", encoding="utf-8").write(s)
print("videos.py patched")
