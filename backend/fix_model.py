import re, shutil
p = "app/models/__init__.py"
src = open(p, encoding="utf-8").read()
shutil.copy(p, p + ".bak")
new = '''class Video(Base):
    __tablename__ = "videos"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    match_id: Mapped[Optional[int]] = mapped_column(ForeignKey("matches.id"))
    filename: Mapped[Optional[str]] = mapped_column(String(300))
    path: Mapped[Optional[str]] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20), default="uploaded")  # uploaded/processing/ready/failed
    error: Mapped[Optional[str]] = mapped_column(String(500))
    fps: Mapped[Optional[float]] = mapped_column(Float)
    duration_s: Mapped[Optional[float]] = mapped_column(Float)
    width: Mapped[Optional[int]] = mapped_column(Integer)
    height: Mapped[Optional[int]] = mapped_column(Integer)
    frame_count: Mapped[Optional[int]] = mapped_column(Integer)


'''
out, n = re.subn(r"class Video\(Base\):.*?(?=class Delivery\(Base\):)", lambda m: new, src, flags=re.S)
assert n == 1, "Video class not found"
open(p, "w", encoding="utf-8").write(out)
print("model updated")
