"""Free assistant: no AI model and no API key. Understands a handful of question types and answers
from the database using the same tools as the AI assistant."""
from sqlalchemy import func, or_, select
from app.models import Player
from app.services.chat_tools import PHASES, run_tool
from app.services.question_parser import parse_question

HELP = (
    "I can answer these kinds of questions from your imported matches:\n"
    "- Who are the best bowlers (or batters) in the death overs, the powerplay or the middle overs? You can add a season such as 2023.\n"
    "- How is V Kohli doing? Use the name as it is stored, for example V Kohli or JJ Bumrah.\n"
    "- How has V Kohli done against JJ Bumrah?\n"
    "Open-ended planning questions need the full AI assistant, which works once an API key is added."
)


def _n(v, digits=2):
    if v is None:
        return "n/a"
    return f"{v:.{digits}f}" if isinstance(v, float) else str(v)


def _scope(phase, season):
    parts = ([f"in the {phase} phase"] if phase else []) + ([f"in {season}"] if season else [])
    return (" " + " ".join(parts)) if parts else ""


def _find(db, token):
    conds = []
    for col in (Player.name, Player.short_name):
        conds += [func.lower(col) == token, col.ilike(f"{token} %"), col.ilike(f"% {token}"), col.ilike(f"% {token} %")]
    stmt = select(Player).where(or_(*conds)).limit(9)
    return db.scalars(stmt).all()


def _resolve(db, words, tokens):
    """Find the players a question mentions. Returns (players, problem_message)."""
    found, seen, used = [], set(), set()

    def add(p):
        if p.id not in seen:
            seen.add(p.id)
            found.append(p)

    for i in range(len(words) - 1):  # full stored names first, such as "v kohli"
        pair = f"{words[i]} {words[i + 1]}"
        rows = db.scalars(select(Player).where(or_(func.lower(Player.name) == pair, func.lower(Player.short_name) == pair)).limit(2)).all()
        if len(rows) == 1:
            add(rows[0])
            used.update((words[i], words[i + 1]))
    for t in tokens:  # then single words, such as "kohli"
        if t in used:
            continue
        rows = _find(db, t)
        if len(rows) == 1:
            add(rows[0])
        elif len(rows) > 1:
            names = ", ".join(p.name for p in rows[:6])
            return None, f"Several players match \"{t}\": {names}. Please type the name as stored, for example \"V Kohli\"."
    return found, None


def _top(db, kind, phase, season, limit, used):
    res = run_tool(db, "top_players", {"kind": kind, "phase": phase, "season": season, "limit": limit})
    used.append("top_players")
    if "error" in res:
        return f"Sorry, I could not get the rankings: {res['error']}"
    rows = res["players"]
    if not rows:
        return f"No {kind} qualify{_scope(phase, season)}. Try a different season or phase."
    lines = [f"Top {kind}{_scope(phase, season)} by efficiency score (0-100, compared with other players who faced or bowled at least 120 balls):"]
    for r in rows:
        s = r["stats"]
        if kind == "bowlers":
            lines.append(f"{r['rank']}. {r['name']}: score {_n(r['score'])}, economy {_n(s['economy'])}, {s['wickets']} wickets, dot balls {_n(s['dot_ball_pct'], 1)}%")
        else:
            lines.append(f"{r['rank']}. {r['name']}: score {_n(r['score'])}, {s['runs']} runs, strike rate {_n(s['strike_rate'])}, average {_n(s['average'])}")
    return "\n".join(lines)


def _by_phase(res, key, label):
    bp = res.get("by_phase", {})
    items = [f"{p} {_n(bp[p][key])}" for p in PHASES if p in bp and bp[p].get(key) is not None]
    return f" By phase, {label}: {', '.join(items)}." if items else ""


def _player_stats(db, p, kind, phase, season, used):
    out = []
    args = {"player_id": p.id, "phase": phase, "season": season}
    scope = _scope(phase, season)
    if kind in (None, "bowlers"):
        r = run_tool(db, "get_bowler_stats", args)
        used.append("get_bowler_stats")
        o = r.get("overall")
        if o and o["balls"] > 0:
            out.append(f"{p.name} bowling{scope}: {o['overs']} overs, {o['wickets']} wickets, economy {_n(o['economy'])}, average {_n(o['average'])}, "
                       f"strike rate {_n(o['strike_rate'])}, dot balls {_n(o['dot_ball_pct'], 1)}%, boundaries {_n(o['boundary_pct'], 1)}% of balls."
                       + _by_phase(r, "economy", "economy"))
    if kind in (None, "batters"):
        r = run_tool(db, "get_batter_stats", args)
        used.append("get_batter_stats")
        o = r.get("overall")
        if o and o["balls"] > 0:
            out.append(f"{p.name} batting{scope}: {o['innings']} innings, {o['runs']} runs, average {_n(o['average'])}, strike rate {_n(o['strike_rate'])}, "
                       f"highest {_n(o['highest_score'])}, {o['fours']} fours and {o['sixes']} sixes, dot balls {_n(o['dot_ball_pct'], 1)}%."
                       + _by_phase(r, "strike_rate", "strike rate"))
    return "\n".join(out) if out else f"I found {p.name}, but there is no {kind[:-1] + ' ' if kind else ''}data{scope} in the imported matches."


def _matchup(db, a, b, used):
    best = None
    for bowler, batter in ((a, b), (b, a)):  # we do not know who bowls, so try both ways
        r = run_tool(db, "get_matchup", {"bowler_id": bowler.id, "batter_id": batter.id})
        used.append("get_matchup")
        line = r.get("batter_line_vs_bowler")
        if line and (best is None or line["balls"] > best[2]["balls"]):
            best = (bowler, batter, line)
    if not best or best[2]["balls"] == 0:
        return f"No deliveries between {a.name} and {b.name} in the imported matches."
    bowler, batter, s = best
    text = (f"{batter.name} against {bowler.name}: {s['balls']} balls, {s['runs']} runs, {s['dismissals']} dismissals, "
            f"strike rate {_n(s['strike_rate'])}, dot balls {_n(s['dot_ball_pct'], 1)}%, boundaries {_n(s['boundary_pct'], 1)}% of balls.")
    if s["balls"] < 30:
        text += f" That is only {s['balls']} balls, so treat it with caution."
    return text


def answer(db, text):
    """Returns (reply, tools_used)."""
    q = parse_question(text)
    used = []
    players, problem = _resolve(db, q["words"], q["tokens"])
    if problem:
        return problem, used
    if len(players) >= 2 and q["wants_matchup"]:
        return _matchup(db, players[0], players[1], used), used
    if players:
        return "\n\n".join(_player_stats(db, p, q["kind"], q["phase"], q["season"], used) for p in players[:2]), used
    if q["wants_top"] or q["kind"] or q["phase"]:
        if q["kind"]:
            return _top(db, q["kind"], q["phase"], q["season"], q["limit"], used), used
        return "\n\n".join(_top(db, k, q["phase"], q["season"], min(q["limit"], 3), used) for k in ("bowlers", "batters")), used
    return HELP, used
