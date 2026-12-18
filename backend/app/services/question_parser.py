"""Turn a typed question into filters and intent. Pure Python (no database), so it is easy to test."""
import re

PHASE_WORDS = {
    "powerplay": ("powerplay", "power play", "power-play", "new ball", "first six", "first 6"),
    "middle": ("middle overs", "middle phase", "middle"),
    "death": ("death", "last overs", "final overs", "slog", "end overs", "last four", "last 4"),
}
BOWL = ("bowler", "bowlers", "bowling", "bowl", "economy", "wicket", "wickets", "dot ball", "dot balls")
BAT = ("batter", "batters", "batsman", "batsmen", "batting", "bat", "runs", "strike rate", "scorer", "scorers", "average")
TOP_WORDS = ("best", "top", "most efficient", "efficient", "leading", "leaders", "rank", "ranking", "ranked", "better")
MATCHUP_WORDS = ("vs", "versus", "against", "head to head", "head-to-head", "matchup")
STOP = set("""the an of in to is are was were how has have had do does did done who what which when where me my our we
show give tell about for on at by with and or compare comparison stats stat performance perform performing doing
player players overs over phase season year ipl t20 all time career good worst can you please get find list
their his her him them this that these those from into than then also just more most much very really there hello hey""".split())


def _has(low, words):
    return re.search(r"\b(?:%s)\b" % "|".join(re.escape(w) for w in words), low) is not None


def parse_question(text):
    low = text.lower().strip()
    phase = next((p for p, words in PHASE_WORDS.items() if _has(low, words)), None)
    m = re.search(r"\b(20\d{2})\b", low)
    bowl, bat = _has(low, BOWL), _has(low, BAT)
    lm = re.search(r"\b(?:top|best)\s+(\d{1,2})\b", low) or re.search(r"\b(\d{1,2})\s+(?:best|top)\b", low)

    keyword_tokens = set()
    for group in (BOWL, BAT, TOP_WORDS, MATCHUP_WORDS, *PHASE_WORDS.values()):
        for phrase in group:
            keyword_tokens.update(re.findall(r"[a-z']+", phrase))

    words = re.findall(r"[a-z']+", re.sub(r"'s\b", "", low))  # drop possessives: kohli's -> kohli
    tokens = [w for w in words if len(w) >= 3 and w not in STOP and w not in keyword_tokens]
    return {
        "phase": phase,
        "season": int(m.group(1)) if m else None,
        "kind": "bowlers" if bowl and not bat else "batters" if bat and not bowl else None,
        "wants_top": _has(low, TOP_WORDS),
        "wants_matchup": _has(low, MATCHUP_WORDS),
        "limit": min(int(lm.group(1)), 15) if lm else 5,
        "words": words,
        "tokens": tokens,
    }
