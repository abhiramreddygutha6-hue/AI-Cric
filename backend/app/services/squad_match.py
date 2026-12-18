"""Match a full name from a squad list to a player in the database (which may know only 'V Kohli').
Pure Python: players are any objects with id, name and short_name."""
import difflib
import re


def normalize(name):
    name = (name or "").lower().replace(".", "")
    return re.sub(r"[^a-z0-9]+", " ", name).strip()


def short_forms(full):
    """Likely scorecard spellings of a full name: 'Rohit Gurunath Sharma' -> 'rg sharma', 'r gurunath sharma', 'r sharma'."""
    toks = normalize(full).split()
    if len(toks) < 2:
        return set()
    first, last = toks[:-1], toks[-1]
    return {f"{''.join(t[0] for t in first)} {last}", f"{toks[0][0]} {' '.join(toks[1:])}", f"{toks[0][0]} {last}"}


def scorecard_style(full):
    """'Harshit Rana' -> 'H Rana', 'Rohit Gurunath Sharma' -> 'RG Sharma' (how Cricsheet writes names)."""
    toks = re.sub(r"\.", "", full or "").split()
    if len(toks) < 2:
        return full
    return "".join(t[0].upper() for t in toks[:-1]) + " " + toks[-1]


class Index:
    def __init__(self, players=()):
        self.by_key = {}
        self.by_initial = {}  # (first initial, surname) -> ids, for scorecard names such as 'RD Gaikwad'
        self.players = []
        for p in players:
            self.add(p)

    def add(self, p):
        self.players.append(p)
        for n in (p.name, p.short_name):
            if n:
                self.by_key.setdefault(normalize(n), set()).add(p.id)
                toks = normalize(n).split()
                if len(toks) >= 2 and len(toks[0]) <= 3:  # the first word is initials
                    self.by_initial.setdefault((toks[0][0], toks[-1]), set()).add(p.id)

    def match(self, name):
        """Returns (player_id or None, how). how: exact, initials, ambiguous or none."""
        ids = self.by_key.get(normalize(name), set())
        if len(ids) == 1:
            return next(iter(ids)), "exact"
        if len(ids) > 1:
            return None, "ambiguous"
        toks = normalize(name).split()
        if len(toks) >= 3:  # 'Rohit Gurunath Sharma' -> 'RG Sharma': the middle name narrows it down
            found = set()
            for form in short_forms(name):
                found |= self.by_key.get(form, set())
            if len(found) == 1:
                return next(iter(found)), "initials"
        if len(toks) >= 2:  # 'Ruturaj Gaikwad' -> 'RD Gaikwad': same first initial and surname
            found = self.by_initial.get((toks[0][0], toks[-1]), set())
            if len(found) == 1:
                return next(iter(found)), "initials"
            if len(found) > 1:
                return None, "ambiguous"  # never guess between two people
        return None, "none"

    def similar(self, name, n=2):
        keys = list(self.by_key)
        return [k for k in difflib.get_close_matches(normalize(name), keys, n=n, cutoff=0.8)]
