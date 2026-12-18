One text file per season (2026.txt, 2025.txt ...). Paste squads straight from the IPL website or an article:
  # 2025                          the season (a file can hold several seasons)
  ## Mumbai Indians               the team (old names are fine: Delhi Daredevils becomes Delhi Capitals)
  Hardik Pandya, *Trent Boult     names separated by commas, or one per line
  *Will Jacks | 5.25 | auction    optional:  name | price in crore | how they joined (retained / auction / trade / replacement)
  Rishabh Pant (c)                (c) marks the captain
A * in front of a name marks an overseas player (the IPL website and its articles use the same mark). If a team block
has at least one *, everyone without one is treated as Indian. Lines starting with ; are notes.
Then, from the backend folder:   python -m app.cli_squads
Names that match nobody are added as new players and listed in the report; put corrections in data/squad_aliases.csv.
