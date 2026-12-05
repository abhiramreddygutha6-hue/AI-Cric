import io
import json
from datetime import date

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.models import Match, Team
from app.routes import chat, premium


def _app(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'premium.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False)
    app = FastAPI()
    app.include_router(premium.router)

    def override_get_db():
        db = sessions()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return app, engine, sessions


def test_live_no_key_returns_empty_state(tmp_path, monkeypatch):
    monkeypatch.delenv("CRICKET_API_KEY", raising=False)
    app, engine, sessions = _app(tmp_path, monkeypatch)
    with TestClient(app) as client:
        response = client.get("/live")
        assert response.status_code == 200
        assert response.json()["configured"] is False
        assert response.json()["matches"] == []
        assert "not configured" in response.json()["message"]
    engine.dispose()


def test_live_mocked_provider_response(tmp_path, monkeypatch):
    monkeypatch.setenv("CRICKET_API_KEY", "test-key")
    app, engine, sessions = _app(tmp_path, monkeypatch)
    premium._live_cache["expires"] = 0.0
    premium._live_cache["payload"] = None

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return json.dumps(
                {
                    "data": [
                        {
                            "id": "1",
                            "name": "Example A vs Example B",
                            "status": "Live",
                            "teams": [{"name": "Example A"}, {"name": "Example B"}],
                            "score": [
                                {"inning": "Example A", "r": 120, "w": 3, "o": 15.2},
                            ],
                            "matchType": "T20",
                        }
                    ]
                }
            ).encode("utf-8")

    monkeypatch.setattr(premium.urllib.request, "urlopen", lambda *args, **kwargs: Response())
    with TestClient(app) as client:
        response = client.get("/live")
        assert response.status_code == 200
        body = response.json()
        assert body["configured"] is True
        assert body["matches"][0]["teams"] == ["Example A", "Example B"]
        assert body["matches"][0]["scores"][0]["runs"] == 120
    engine.dispose()


def test_waitlist_predictor_records_and_fantasy(tmp_path, monkeypatch):
    app, engine, sessions = _app(tmp_path, monkeypatch)
    with sessions() as db:
        team1 = Team(name="Team Alpha")
        team2 = Team(name="Team Beta")
        db.add_all([team1, team2])
        db.flush()
        db.add(
            Match(
                team1_id=team1.id,
                team2_id=team2.id,
                venue="Test Ground",
                match_date=date(2024, 1, 1),
                match_type="T20",
                winner_id=team1.id,
            )
        )
        db.commit()
        team1_id = team1.id
        team2_id = team2.id

    with TestClient(app) as client:
        waitlist = client.post("/waitlist", json={"email": "fan@example.com"})
        assert waitlist.status_code == 200
        assert waitlist.json()["joined"] is True
        duplicate = client.post("/waitlist", json={"email": "fan@example.com"})
        assert duplicate.status_code == 200

        prediction = client.get(
            f"/predict?team1_id={team1_id}&team2_id={team2_id}&venue=Test%20Ground&match_type=T20"
        )
        assert prediction.status_code == 200
        assert prediction.json()["badge"] == "AI PREDICTION"
        assert prediction.json()["historical_matches"] == 1

        records = client.get("/records?limit=10")
        assert records.status_code == 200
        assert "top_run_scorers" in records.json()
        assert "top_wicket_takers" in records.json()

        fantasy = client.get("/fantasy/picks?limit=10")
        assert fantasy.status_code == 200
        assert "batter_picks" in fantasy.json()
        assert "bowler_picks" in fantasy.json()
    engine.dispose()


def test_assistant_alias_returns_grounded_response(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'assistant.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    app = FastAPI()
    app.include_router(chat.router)

    def override_get_db():
        db = sessions()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        response = client.post(
            "/assistant",
            json={"messages": [{"role": "user", "content": "Which teams are available?"}]},
        )
        assert response.status_code == 200
        assert "reply" in response.json()
        assert response.json()["mode"] in {"local", "ai"}
    engine.dispose()
