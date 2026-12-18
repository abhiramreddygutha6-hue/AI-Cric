import os
import threading
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.database import Base, engine
from app.migrate import ensure_schema
import app.models  # noqa: F401  (registers tables)
from app.routes import analytics, chat, imports, matches, matchups, people, players, rankings, roles, scorecard, stats, teams, teams_detail
from app.progress import router as progress_router

def _warm_caches():
    """Calculate the slow rankings once at startup so the first visitor does not wait.
    Set AICRIC_WARM=0 to turn this off."""
    try:
        from app.database import SessionLocal
        from app.routes import analytics, rankings, roles
        from app.services import cache
        with SessionLocal() as db:
            cache.get_or_compute(("bowlers", 120, None, None, None), lambda: rankings._bowlers(db, 120, None, None, None))
            cache.get_or_compute(("batters", 120, None, None, None), lambda: rankings._batters(db, 120, None, None, None))
            roles._roles(db)
            analytics._league(db)
    except Exception:  # noqa: BLE001  (warming is only an optimisation)
        pass


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    ensure_schema(engine)
    recover_interrupted_jobs()
    try:  # unify renamed teams (Delhi Daredevils -> Delhi Capitals and so on)
        from app.database import SessionLocal
        from app.services.team_merge import merge_known_renames
        with SessionLocal() as db:
            merge_known_renames(db)
            db.commit()
    except Exception:  # noqa: BLE001  (never stop the app from starting)
        pass
    if os.getenv("AICRIC_WARM", "1") != "0":
        threading.Thread(target=_warm_caches, daemon=True).start()
    yield


app = FastAPI(title="AiCric API", version="1.1.0", lifespan=lifespan)
allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "AICRIC_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["*"],
)
app.include_router(teams.router)
app.include_router(players.router)
app.include_router(matches.router)
app.include_router(imports.router)
app.include_router(stats.router)
app.include_router(rankings.router)
app.include_router(chat.router)
app.include_router(roles.router)
app.include_router(scorecard.router)
app.include_router(analytics.router)
app.include_router(teams_detail.router)
app.include_router(people.router)
app.include_router(matchups.router)
from app.videos import recover_interrupted_jobs, router as videos_router
app.include_router(videos_router)
app.include_router(progress_router)
from app.routes import premium
app.include_router(premium.router)


@app.get("/health")
def health():
    return {"status": "ok"}
