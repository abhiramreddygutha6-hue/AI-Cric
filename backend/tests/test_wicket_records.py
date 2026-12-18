from datetime import date

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.models import Delivery, Match, Player, Team
from app.routes import players, premium, rankings, scorecard, stats
from app.services import cache


def _client(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'wickets.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, autoflush=False)
    app = FastAPI()
    for router in (premium.router, players.router, rankings.router, scorecard.router, stats.router):
        app.include_router(router)

    def override_get_db():
        db = sessions()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app), engine, sessions


def _delivery(db, match_id, bowler_id, batter_id, over_no, ball_no, *,
              wicket_kind=None, runs_batter=0, extra_type=None, runs_extras=0):
    db.add(Delivery(
        match_id=match_id,
        innings=1,
        over_no=over_no,
        ball_no=ball_no,
        batting_team_id=None,
        bowler_id=bowler_id,
        batter_id=batter_id,
        non_striker_id=None,
        runs_batter=runs_batter,
        runs_extras=runs_extras,
        runs_total=runs_batter + runs_extras,
        extra_type=extra_type,
        is_wicket=wicket_kind is not None,
        wicket_kind=wicket_kind,
        player_out_id=batter_id if wicket_kind else None,
    ))


def test_wicket_totals_use_credited_dismissals_and_match_scorecards(tmp_path):
    client, engine, sessions = _client(tmp_path)
    cache.clear()
    with sessions() as db:
        team1, team2 = Team(name="Team One"), Team(name="Team Two")
        db.add_all((team1, team2))
        db.flush()
        bowler = Player(name="Alpha Bowler")
        duplicate_name_one = Player(name="Shared Bowler")
        duplicate_name_two = Player(name="Shared Bowler")
        batter = Player(name="Batter")
        db.add_all((bowler, duplicate_name_one, duplicate_name_two, batter))
        db.flush()
        first_match = Match(
            team1_id=team1.id, team2_id=team2.id, match_date=date(2024, 1, 1),
            match_type="T20",
        )
        second_match = Match(
            team1_id=team1.id, team2_id=team2.id, match_date=date(2024, 1, 2),
            match_type="T20",
        )
        db.add_all((first_match, second_match))
        db.flush()
        bowler_id, duplicate_id_one, duplicate_id_two, batter_id = (
            bowler.id, duplicate_name_one.id, duplicate_name_two.id, batter.id,
        )
        first_match_id, second_match_id = first_match.id, second_match.id

        first_innings = (
            ("bowled", 0), ("caught", 2), ("run out", 1),
            ("retired hurt", 0), (None, 3), ("retired out", 0),
        )
        for ball_no, (kind, runs) in enumerate(first_innings, start=1):
            _delivery(db, first_match_id, bowler_id, batter_id, 0, ball_no,
                      wicket_kind=kind, runs_batter=runs)
        second_innings = (
            ("hit wicket", 4), ("obstructing the field", 0), (None, 0),
            (None, 0), (None, 1), ("retired not out", 0),
        )
        for ball_no, (kind, runs) in enumerate(second_innings, start=1):
            extra_type = "wides" if ball_no == 4 else "noballs" if ball_no == 5 else None
            _delivery(
                db, second_match_id, bowler_id, batter_id, 0, ball_no,
                wicket_kind=kind,
                runs_batter=runs,
                extra_type=extra_type,
                runs_extras=1 if extra_type else 0,
            )
        for player_id, match_id, over_no in (
            (duplicate_id_one, first_match_id, 1),
            (duplicate_id_two, second_match_id, 1),
        ):
            for ball_no in range(1, 7):
                _delivery(
                    db, match_id, player_id, batter_id, over_no, ball_no,
                    wicket_kind="caught" if ball_no == 1 else None,
                )
        db.commit()

    with client:
        records = client.get("/records?limit=10").json()
        wicket_rows = records["top_wicket_takers"]
        assert [(row["player_id"], row["wickets"]) for row in wicket_rows] == [
            (bowler_id, 3), (duplicate_id_one, 1), (duplicate_id_two, 1),
        ]
        alpha = wicket_rows[0]
        assert alpha["matches_played"] == 2
        assert alpha["average"] == 4.33
        assert alpha["economy"] == 7.8
        assert alpha["strike_rate"] == 3.33

        # Two same-named players remain distinct because aggregation uses player IDs.
        assert len({row["player_id"] for row in wicket_rows}) == len(wicket_rows)
        assert client.get(f"/players/{bowler_id}").json()["name"] == "Alpha Bowler"
        assert client.get(f"/stats/bowlers/{bowler_id}").json()["overall"]["wickets"] == 3

        scorecard = client.get(f"/matches/{first_match_id}/scorecard").json()
        alpha_scorecard = next(
            line for line in scorecard["innings"][0]["bowling"]
            if line["player_id"] == bowler_id
        )
        assert alpha_scorecard["wickets"] == 2

        fantasy = client.get("/fantasy/picks?limit=10").json()
        alpha_pick = next(row for row in fantasy["bowler_picks"] if row["player_id"] == bowler_id)
        assert alpha_pick["wickets"] == 3
        assert alpha_pick["balls"] == 10

        bowler_rankings = client.get("/rankings/bowlers?min_balls=1&limit=10").json()
        alpha_ranking = next(row for row in bowler_rankings if row["player_id"] == bowler_id)
        assert alpha_ranking["stats"]["wickets"] == 3
        batter_rankings = client.get("/rankings/batters?min_balls=1&limit=10")
        assert batter_rankings.status_code == 200
    cache.clear()
    engine.dispose()


def test_records_returns_empty_wicket_list_without_deliveries(tmp_path):
    client, engine, _ = _client(tmp_path)
    with client:
        response = client.get("/records?limit=10")
    assert response.status_code == 200
    assert response.json()["top_wicket_takers"] == []
    engine.dispose()
