"""Which team names are the same franchise. Follows the IPL's own listing of ten current teams:
renamed franchises are merged under their current name, and spelling variants of one name are unified.

Not merged on purpose: Deccan Chargers (ended in 2012; Sunrisers Hyderabad is a different franchise that
joined in 2013), Gujarat Lions (not Gujarat Titans), Rising Pune Supergiant (stood in for Chennai Super Kings
in 2016 and 2017), Kochi Tuskers Kerala. They stay as their own former teams.
Edit CANONICAL to change this. Running the app applies it to existing data and to every new import."""

CANONICAL = {
    "Royal Challengers Bangalore": "Royal Challengers Bengaluru",
    "Delhi Daredevils": "Delhi Capitals",
    "Kings XI Punjab": "Punjab Kings",
    "Rising Pune Supergiants": "Rising Pune Supergiant",
    "Pune Warriors": "Pune Warriors India",
}

CURRENT_IPL = [
    "Chennai Super Kings", "Delhi Capitals", "Gujarat Titans", "Kolkata Knight Riders", "Lucknow Super Giants",
    "Mumbai Indians", "Punjab Kings", "Rajasthan Royals", "Royal Challengers Bengaluru", "Sunrisers Hyderabad",
]
FORMER_IPL = ["Deccan Chargers", "Gujarat Lions", "Kochi Tuskers Kerala", "Pune Warriors India", "Rising Pune Supergiant"]


def canonical_team(name):
    if not isinstance(name, str):
        return name
    name = name.strip()
    return CANONICAL.get(name, name)


def former_names(name):
    return sorted(old for old, new in CANONICAL.items() if new == name)
