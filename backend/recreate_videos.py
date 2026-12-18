from sqlalchemy import inspect, text
from app.database import engine
from app.models import Video
if inspect(engine).has_table("videos"):
    with engine.connect() as c:
        n = c.execute(text("SELECT COUNT(*) FROM videos")).scalar()
    print("existing rows:", n)
    if n:
        raise SystemExit("videos table has data - stopping, tell me")
Video.__table__.drop(engine, checkfirst=True)
Video.__table__.create(engine)
print("videos table recreated")
