from datetime import date

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import Delivery, Match, Player, Team, Tournament


def test_overview_filters_match_analytics_and_all_rounders(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'upgrades.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False)

    with sessions() as db:
        t1 = Team(name="Team One")
        t2 = Team(name="Team Two")
        tr = Tournament(name="Test League")
        p1 = Player(name="All Rounder A")
        p2 = Player(name="Batter B")
        p3 = Player(name="Bowler C")
        db.add_all([t1, t2, tr, p1, p2, p3])
        db.flush()

        m = Match(
            tournament_id=tr.id,
            team1_id=t1.id,
            team2_id=t2.id,
            venue="Test Stadium",
            match_date=date(2024, 4, 10),
            match_type="T20",
            winner_id=t1.id,
        )
        db.add(m)
        db.flush()

        deliveries = []
        # Innings 1: p1 & p2 bat against p3 (10 balls)
        for ball in range(1, 11):
            deliveries.append(
                Delivery(
                    match_id=m.id,
                    innings=1,
                    over_no=0 if ball <= 6 else 16,
                    ball_no=ball if ball <= 6 else ball - 6,
                    batting_team_id=t1.id,
                    bowler_id=p3.id,
                    batter_id=p1.id if ball <= 6 else p2.id,
                    non_striker_id=p2.id if ball <= 6 else p1.id,
                    runs_batter=4 if ball % 2 == 0 else 1,
                    runs_extras=0,
                    runs_total=4 if ball % 2 == 0 else 1,
                    phase="powerplay" if ball <= 6 else "death",
                )
            )
        # Innings 2: p2 bats against p1 (6 balls) so p1 qualifies as all-rounder at min_balls=5
        for ball in range(1, 7):
            deliveries.append(
                Delivery(
                    match_id=m.id,
                    innings=2,
                    over_no=8,
                    ball_no=ball,
                    batting_team_id=t2.id,
                    bowler_id=p1.id,
                    batter_id=p2.id,
                    non_striker_id=p3.id,
                    runs_batter=1,
                    runs_extras=0,
                    runs_total=1,
                    is_wicket=(ball == 6),
                    wicket_kind="bowled" if ball == 6 else None,
                    player_out_id=p2.id if ball == 6 else None,
                    phase="middle",
                )
            )
        db.add_all(deliveries)
        db.commit()
        match_id = m.id

    def override_get_db():
        db = sessions()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as client:
            ov = client.get("/overview")
            assert ov.status_code == 200
            body = ov.json()
            assert body["counts"]["matches"] == 1
            assert body["counts"]["deliveries"] == 16

            flt = client.get("/matches/filters")
            assert flt.status_code == 200
            assert "Test League" in flt.json()["tournaments"]
            assert 2024 in flt.json()["seasons"]

            ma = client.get(f"/matches/{match_id}/analytics")
            assert ma.status_code == 200
            inn1 = ma.json()["innings"][0]
            assert len(inn1["phases"]) == 3
            assert inn1["run_distribution"]["fours"] >= 1
            assert len(inn1["batter_vs_bowler"]) >= 1

            ar = client.get("/rankings/all-rounders?min_balls=5")
            assert ar.status_code == 200
            assert len(ar.json()) == 1
            assert ar.json()[0]["name"] == "All Rounder A"
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
