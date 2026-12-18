import { Link } from 'react-router-dom'
import { ScatterPlot } from '../components/charts.jsx'
import ScoreRing from '../components/ScoreRing.jsx'
import { PlayerAvatar } from '../components/Identity.jsx'
import ExportCsv from '../components/ExportCsv.jsx'
import { EmptyState, ErrorState, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'
import Term from '../components/Term.jsx'
import { useUrlState } from '../services/useUrlState.js'
import { qs } from '../services/api.js'
import { useApi } from '../services/useApi.js'
import { fmt, pct, SEASONS } from '../services/format.js'

const BOWLER_COLS = [
  ['Overs', (s) => s.overs], ['Wkts', (s) => s.wickets], ['Econ', (s) => fmt(s.economy)],
  ['SR', (s) => fmt(s.strike_rate)], ['Dot %', (s) => pct(s.dot_ball_pct)], ['Bdry %', (s) => pct(s.boundary_pct)],
]
const BATTER_COLS = [
  ['Runs', (s) => s.runs], ['Avg', (s) => fmt(s.average)], ['SR', (s) => fmt(s.strike_rate)],
  ['Dot %', (s) => pct(s.dot_ball_pct)], ['Bdry %', (s) => pct(s.boundary_pct)],
  ['4s', (s) => s.fours], ['6s', (s) => s.sixes],
]

export default function Rankings() {
  const [f, setF] = useUrlState({ kind: 'bowlers', phase: '', season: '', tournament: '', minBalls: '120' })
  const { kind, phase, season, tournament } = f
  const minBalls = Number(f.minBalls)
  const setKind = (v) => setF({ kind: v })
  const setPhase = (v) => setF({ phase: v })
  const setSeason = (v) => setF({ season: v })
  const setTournament = (v) => setF({ tournament: v })
  const setMinBalls = (v) => setF({ minBalls: v })

  const filtersMeta = useApi('/matches/filters')
  const path = `/rankings/${kind}${qs({ limit: 40, min_balls: minBalls, phase, season, tournament })}`
  const { data, error, loading } = useApi(path)
  const isAllRounder = kind === 'all-rounders'
  const cols = kind === 'bowlers' ? BOWLER_COLS : BATTER_COLS

  return (
    <div className="premium-page">
      <SectionHeader eyebrow="EFFICIENCY LEADERBOARDS" title="Player Rankings" />

      <div className="filters">
        <div className="tabs">
          <button className={kind === 'bowlers' ? 'active' : ''} onClick={() => setKind('bowlers')}>Bowlers</button>
          <button className={kind === 'batters' ? 'active' : ''} onClick={() => setKind('batters')}>Batters</button>
          <button className={kind === 'all-rounders' ? 'active' : ''} onClick={() => setKind('all-rounders')}>All-rounders</button>
        </div>
        <label>Phase
          <select value={phase} onChange={(e) => setPhase(e.target.value)}>
            <option value="">All phases</option>
            <option value="powerplay">Powerplay</option>
            <option value="middle">Middle</option>
            <option value="death">Death</option>
          </select>
        </label>
        <label>Tournament
          <select value={tournament} onChange={(e) => setTournament(e.target.value)}>
            <option value="">All tournaments</option>
            {(filtersMeta.data?.tournaments || []).map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
        </label>
        <label>Season
          <select value={season} onChange={(e) => setSeason(e.target.value)}>
            <option value="">All seasons</option>
            {SEASONS.map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
        </label>
        <label>Min balls
          <select value={minBalls} onChange={(e) => setMinBalls(Number(e.target.value))}>
            {[30, 60, 120, 240, 480].map((n) => <option key={n} value={n}>{n}</option>)}
          </select>
        </label>
      </div>

      <p className="muted" style={{ margin: 0 }}>
        Efficiency Score (0–100) combines percentile ranks among qualified players with at least {minBalls} balls
        {kind === 'bowlers'
          ? ' (economy, strike rate, dot-ball %, boundary %).'
          : kind === 'batters'
            ? ' (strike rate, average, boundary %, dot-ball %).'
            : ' in both batting and bowling.'}
      </p>

      <GlassCard>
        {loading && <Skeleton rows={6} />}
        {error && <ErrorState title="Rankings unavailable" text={error} />}
        {data && data.length === 0 && (
          <EmptyState title="No players qualify" text="Lower the minimum balls threshold or clear phase/season filters." />
        )}
        {data && data.length > 0 && !isAllRounder && (
          <div className="table-wrap">
            <ExportCsv
              filename={`aicric-${kind}-rankings.csv`}
              headers={['Rank', 'Player', 'Score', ...cols.map(([l]) => l)]}
              rows={data.map((r) => [r.rank, r.name, r.score, ...cols.map(([, get]) => get(r.stats))])}
            />
            <table className="table">
              <thead>
                <tr>
                  <th>#</th>
                  <th>Player</th>
                  <th><Term label="Score" /></th>
                  {cols.map(([label]) => <th key={label}><Term label={label} /></th>)}
                </tr>
              </thead>
              <tbody>
                {data.map((r) => (
                  <tr key={r.player_id} title={Object.entries(r.components || {}).map(([k, v]) => `${k}: ${v}`).join('  |  ')}>
                    <td><strong>{r.rank}</strong></td>
                    <td className="player-cell"><PlayerAvatar name={r.name} size={28} /><Link to={`/players/${r.player_id}`}>{r.name}</Link></td>
                    <td><ScoreRing score={r.score} size={38} /></td>
                    {cols.map(([label, get]) => <td key={label}>{get(r.stats)}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {data && data.length > 0 && isAllRounder && (
          <div className="table-wrap">
            <ExportCsv
              filename="aicric-all-rounders-rankings.csv"
              headers={['Rank', 'Player', 'Combined Score', 'Bat Score', 'Bowl Score', 'Runs', 'SR', 'Wickets', 'Econ']}
              rows={data.map((r) => [
                r.rank, r.name, r.score, r.batting_score, r.bowling_score,
                r.batting?.runs, fmt(r.batting?.strike_rate), r.bowling?.wickets, fmt(r.bowling?.economy),
              ])}
            />
            <table className="table">
              <thead>
                <tr>
                  <th>#</th><th>Player</th><th>Combined</th><th>Bat Score</th><th>Bowl Score</th>
                  <th>Runs</th><th>Bat SR</th><th>Wkts</th><th>Econ</th>
                </tr>
              </thead>
              <tbody>
                {data.map((r) => (
                  <tr key={r.player_id}>
                    <td><strong>{r.rank}</strong></td>
                    <td className="player-cell"><PlayerAvatar name={r.name} size={28} /><Link to={`/players/${r.player_id}`}>{r.name}</Link></td>
                    <td><ScoreRing score={r.score} size={38} /></td>
                    <td>{fmt(r.batting_score, 1)}</td>
                    <td>{fmt(r.bowling_score, 1)}</td>
                    <td>{r.batting?.runs ?? '–'}</td>
                    <td>{fmt(r.batting?.strike_rate)}</td>
                    <td>{r.bowling?.wickets ?? '–'}</td>
                    <td>{fmt(r.bowling?.economy)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </GlassCard>

      {data && data.length > 1 && !isAllRounder && (
        <GlassCard>
          <SectionHeader
            eyebrow="EFFICIENCY SCATTER"
            title={kind === 'bowlers' ? 'Economy vs Strike Rate' : 'Strike Rate vs Batting Average'}
          />
          <p className="muted" style={{ marginTop: 0 }}>
            {kind === 'bowlers'
              ? 'Lower-left is best: economical and frequent wicket-takers. Bubble size reflects balls bowled.'
              : 'Upper-right is best: explosive scoring and high consistency. Bubble size reflects balls faced.'}
          </p>
          <ScatterPlot
            xLabel={kind === 'bowlers' ? 'Economy' : 'Strike rate'}
            yLabel={kind === 'bowlers' ? 'Bowling strike rate' : 'Average'}
            color={kind === 'bowlers' ? '#FF647C' : '#29C9D8'}
            points={data.map((r) => ({
              name: r.name,
              x: kind === 'bowlers' ? r.stats.economy : r.stats.strike_rate,
              y: kind === 'bowlers' ? r.stats.strike_rate : r.stats.average,
              z: r.stats.balls,
            }))}
          />
        </GlassCard>
      )}
    </div>
  )
}
