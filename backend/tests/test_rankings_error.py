from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.routes import rankings


def test_rankings_error_returns_clear_json(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'rankings.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False)

    def failing_cache(*args, **kwargs):
        raise RuntimeError("ranking fixture failure")

    monkeypatch.setattr(rankings.cache, "get_or_compute", failing_cache)

    app = FastAPI()
    app.include_router(rankings.router)

    def override_get_db():
        db = sessions()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        for path in (
            "/rankings/bowlers?limit=30&min_balls=120",
            "/rankings/batters?limit=30&min_balls=120",
        ):
            response = client.get(path)
            assert response.status_code == 503
            assert "Rankings unavailable" in response.json()["detail"]
            assert "RuntimeError" in response.json()["detail"]
    engine.dispose()
