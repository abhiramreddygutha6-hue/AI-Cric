// Plain-language definitions shown when hovering a metric name.
const dot = 'Share of balls with no run scored.'
const boundary = 'Share of balls hit for four or six (batting) or conceded as four or six (bowling).'
export const GLOSSARY = {
  economy: 'Runs conceded per over. Byes and leg byes are not charged to the bowler. Lower is better.',
  econ: 'Runs conceded per over. Lower is better.',
  'strike rate': 'Batting: runs per 100 balls. Bowling: balls bowled per wicket, where lower is better.',
  sr: 'Strike rate. Batting: runs per 100 balls. Bowling: balls per wicket.',
  average: 'Batting: runs per dismissal. Bowling: runs conceded per wicket.',
  avg: 'Average. Batting: runs per dismissal. Bowling: runs conceded per wicket.',
  'dot balls': dot, 'dot ball %': dot, 'dot %': dot,
  boundaries: boundary, 'boundary %': boundary, 'bdry %': boundary, 'boundaries conceded': boundary,
  score: 'Efficiency score from 0 to 100: each metric is ranked against other qualified players, then combined with fixed weights.',
  'efficiency score': 'Efficiency score from 0 to 100, relative to other players with enough balls.',
  overs: 'Overs bowled, written as overs.balls, for example 3.4.',
  wkts: 'Wickets credited to the bowler. Run outs are not included.',
  wickets: 'Wickets credited to the bowler. Run outs are not included.',
  innings: 'Innings in which the player batted.',
  'not outs': 'Innings that ended without the batter being dismissed.',
  'win rate': 'Matches won as a share of matches played, excluding nothing: no-results count as played.',
  'win rate batting first': 'Win rate in matches where the team batted first.',
  'win rate chasing': 'Win rate in matches where the team batted second.',
}
