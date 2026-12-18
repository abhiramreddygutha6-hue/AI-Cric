import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { CompareRadar } from '../components/charts.jsx'
import Heatmap from '../components/Heatmap.jsx'
import { PlayerAvatar, RoleBadge, TeamBadge } from '../components/Identity.jsx'
import { EmptyState, ErrorState, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'
import { qs } from '../services/api.js'
import { useApi } from '../services/useApi.js'
import { useUrlState } from '../services/useUrlState.js'
import { fmt, pct, SEASONS } from '../services/format.js'

const BAT_ROWS = [
  ['Innings', (b) => b.innings], ['Runs', (b) => b.runs], ['Average', (b) => fmt(b.average)],
  ['Strike rate', (b) => fmt(b.strike_rate)], ['Boundaries', (b) => pct(b.boundary_pct)], ['Dot balls', (b) => pct(b.dot_ball_pct)],
]
const BOWL_ROWS = [
  ['Overs', (b) => b.overs], ['Wickets', (b) => b.wickets], ['Economy', (b) => fmt(b.economy)],
  ['Average', (b) => fmt(b.average)], ['Strike rate', (b) => fmt(b.strike_rate)], ['Dot balls', (b) => pct(b.dot_ball_pct)],
]

function PlayersCompare() {
  const [selected, setSelected] = useState([])
  const [text, setText] = useState('')
  const [search, setSearch] = useState('')
  useEffect(() => {
    const t = setTimeout(() => setSearch(text.trim()), 260)
    return () => clearTimeout(t)
  }, [text])

  const found = useApi(search.length >= 2 ? `/players${qs({ search, limit: 8 })}` : null)
  const cmp = useApi(selected.length ? `/compare?ids=${selected.map((p) => p.id).join(',')}` : null)
  const list = cmp.data ? cmp.data.players : []

  const side = (key, rows, title) => list.some((p) => p[key]) && (
    <>
      <tr className="group-row"><th colSpan={list.length + 1}>{title}</th></tr>
      {rows.map(([label, get]) => (
        <tr key={title + label}>
          <th>{label}</th>
          {list.map((p) => <td key={p.player.id}>{p[key] ? get(p[key]) : '–'}</td>)}
        </tr>
      ))}
    </>
  )
  const radar = (key) => list.filter((p) => p[key]).map((p) => ({ name: p.player.name, components: p[key].components }))

  return (
    <>
      <div className="filters">
        <label style={{ flex: '1 1 240px' }}>Add players (up to 4)
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Search by name, e.g. kohli" />
        </label>
        <div className="chips">
          {selected.map((p) => (
            <button key={p.id} className="chip-pick" onClick={() => setSelected(selected.filter((x) => x.id !== p.id))} title="Remove">
              {p.name} ×
            </button>
          ))}
        </div>
      </div>

      {search.length >= 2 && found.data && (
        <div className="results">
          {found.data.length === 0 && <span className="muted">No players found.</span>}
          {found.data.filter((p) => !selected.some((s) => s.id === p.id)).map((p) => (
            <button key={p.id} disabled={selected.length >= 4} onClick={() => { setSelected([...selected, { id: p.id, name: p.name }]); setText('') }}>
              + {p.name}
            </button>
          ))}
        </div>
      )}

      {selected.length === 0 && (
        <EmptyState title="Select players to compare" text="Search and add 2 to 4 players above to compare batting, bowling, and percentile radar profiles." />
      )}
      {cmp.loading && <Skeleton rows={5} />}
      {cmp.error && <ErrorState title="Comparison failed" text={cmp.error} />}

      {list.length > 0 && (
        <GlassCard>
          <div className="table-wrap">
            <table className="table compare">
              <thead>
                <tr>
                  <th>Metric</th>
                  {list.map((p) => (
                    <th key={p.player.id}>
                      <div className="player-cell">
                        <PlayerAvatar name={p.player.name} size={30} />
                        <Link to={`/players/${p.player.id}`}>{p.player.name}</Link>
                      </div>
                      <RoleBadge role={p.role} />
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {side('batting', BAT_ROWS, 'Batting')}
                {side('bowling', BOWL_ROWS, 'Bowling')}
                <tr className="group-row"><th colSpan={list.length + 1}>Efficiency score (0–100)</th></tr>
                <tr><th>Batting</th>{list.map((p) => <td key={p.player.id}>{p.batting_rank ? `${fmt(p.batting_rank.score)} (rank #${p.batting_rank.rank})` : '–'}</td>)}</tr>
                <tr><th>Bowling</th>{list.map((p) => <td key={p.player.id}>{p.bowling_rank ? `${fmt(p.bowling_rank.score)} (rank #${p.bowling_rank.rank})` : '–'}</td>)}</tr>
              </tbody>
            </table>
          </div>
          <p className="muted" style={{ fontSize: '0.82rem', marginTop: 10 }}>
            Efficiency scores require at least 120 balls faced or bowled.
          </p>
          <div className="grid-2" style={{ marginTop: 16 }}>
            {radar('batting_rank').length > 0 && <CompareRadar title="Batting profile" players={radar('batting_rank')} />}
            {radar('bowling_rank').length > 0 && <CompareRadar title="Bowling profile" players={radar('bowling_rank')} />}
          </div>
        </GlassCard>
      )}
    </>
  )
}

function TeamsCompare() {
  const teams = useApi('/teams?limit=300')
  const [t1, setT1] = useState('')
  const [t2, setT2] = useState('')
  const [season, setSeason] = useState('')
  const p1 = useApi(t1 ? `/teams/${t1}/profile${qs({ season })}` : null)
  const p2 = useApi(t2 && t2 !== t1 ? `/teams/${t2}/profile${qs({ season })}` : null)

  const a = p1.data
  const b = p2.data
  const h2h = a?.vs_opponents?.find((o) => String(o.opponent_id) === String(t2))

  return (
    <>
      <div className="filters">
        <label>Team A
          <select value={t1} onChange={(e) => setT1(e.target.value)}>
            <option value="">Select team</option>
            {(teams.data || []).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </label>
        <label>Team B
          <select value={t2} onChange={(e) => setT2(e.target.value)}>
            <option value="">Select team</option>
            {(teams.data || []).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
        </label>
        <label>Season
          <select value={season} onChange={(e) => setSeason(e.target.value)}>
            <option value="">All seasons</option>
            {SEASONS.map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
        </label>
      </div>

      {(!t1 || !t2 || t1 === t2) && (
        <EmptyState title="Choose two different teams" text="Pick Team A and Team B to compare win rates, phase run rates, and head-to-head history." />
      )}
      {(p1.loading || p2.loading) && <Skeleton rows={5} />}
      {(p1.error || p2.error) && <ErrorState title="Team comparison unavailable" text={p1.error || p2.error} />}

      {a && b && (
        <GlassCard>
          <div style={{ display: 'flex', justifyContent: 'space-around', alignItems: 'center', flexWrap: 'wrap', gap: 16, marginBottom: 18 }}>
            <Link to={`/teams/${a.team.id}`} className="match-team"><TeamBadge name={a.team.name} size={46} /><span>{a.team.name}</span></Link>
            <span className="muted" style={{ fontWeight: 800 }}>VS</span>
            <Link to={`/teams/${b.team.id}`} className="match-team"><TeamBadge name={b.team.name} size={46} /><span>{b.team.name}</span></Link>
          </div>

          {h2h && (
            <p className="video-tip" style={{ marginBottom: 16 }}>
              Direct Head-to-Head{season ? ` (${season})` : ''}: <strong>{h2h.played}</strong> matches ·{' '}
              {a.team.name} won <strong>{h2h.won}</strong> ({pct(h2h.win_pct)}) ·{' '}
              {b.team.name} won <strong>{h2h.played - h2h.won}</strong>.
            </p>
          )}

          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr><th>Metric</th><th>{a.team.name}</th><th>{b.team.name}</th></tr>
              </thead>
              <tbody>
                <tr><th>Matches Played</th><td>{a.played}</td><td>{b.played}</td></tr>
                <tr><th>Matches Won</th><td>{a.won}</td><td>{b.won}</td></tr>
                <tr><th>Overall Win Rate</th><td><strong>{pct(a.win_pct)}</strong></td><td><strong>{pct(b.win_pct)}</strong></td></tr>
                <tr><th>Batting First Win Rate</th><td>{pct(a.batting_first?.win_pct)}</td><td>{pct(b.batting_first?.win_pct)}</td></tr>
                <tr><th>Chasing Win Rate</th><td>{pct(a.chasing?.win_pct)}</td><td>{pct(b.chasing?.win_pct)}</td></tr>
                <tr><th>Powerplay Batting RPO</th><td>{fmt(a.phases?.batting_runs_per_over?.powerplay)}</td><td>{fmt(b.phases?.batting_runs_per_over?.powerplay)}</td></tr>
                <tr><th>Middle Overs Batting RPO</th><td>{fmt(a.phases?.batting_runs_per_over?.middle)}</td><td>{fmt(b.phases?.batting_runs_per_over?.middle)}</td></tr>
                <tr><th>Death Overs Batting RPO</th><td>{fmt(a.phases?.batting_runs_per_over?.death)}</td><td>{fmt(b.phases?.batting_runs_per_over?.death)}</td></tr>
                <tr><th>Death Overs Bowling RPO</th><td>{fmt(a.phases?.bowling_runs_per_over?.death)}</td><td>{fmt(b.phases?.bowling_runs_per_over?.death)}</td></tr>
              </tbody>
            </table>
          </div>
        </GlassCard>
      )}
    </>
  )
}

function Matrix() {
  const [season, setSeason] = useState('')
  const bats = useApi(`/rankings/batters${qs({ limit: 8, season })}`)
  const bowls = useApi(`/rankings/bowlers${qs({ limit: 8, season })}`)
  const ready = bats.data && bowls.data && bats.data.length > 0 && bowls.data.length > 0
  const path = ready
    ? `/matchups/matrix?bowler_ids=${bowls.data.map((r) => r.player_id).join(',')}&batter_ids=${bats.data.map((r) => r.player_id).join(',')}`
    : null
  const grid = useApi(path)

  let heat = null
  if (grid.data) {
    const by = {}
    grid.data.cells.forEach((c) => { by[`${c.bowler_id}-${c.batter_id}`] = c })
    const cells = grid.data.bowlers.map((bw) => grid.data.batters.map((bt) => {
      const c = by[`${bw.id}-${bt.id}`]
      if (!c || c.balls === 0) return { text: '–', score: null }
      const title = `${bt.name} against ${bw.name}: ${c.runs} runs off ${c.balls} balls, ${c.dismissals} dismissals`
      if (c.balls < 12) return { text: '–', sub: `${c.balls}b`, score: null, title: `${title} (too few balls)` }
      return { text: String(Math.round(c.strike_rate)), sub: `${c.balls}b ${c.dismissals}w`, score: Math.max(0, Math.min(1, (c.strike_rate - 90) / 110)), title }
    }))
    heat = <Heatmap corner="Bowler / Batter" rows={grid.data.bowlers.map((b) => b.name)} cols={grid.data.batters.map((b) => b.name)} cells={cells} />
  }

  return (
    <GlassCard>
      <div className="filters">
        <label>Season
          <select value={season} onChange={(e) => setSeason(e.target.value)}>
            <option value="">All seasons</option>
            {SEASONS.map((y) => <option key={y} value={y}>{y}</option>)}
          </select>
        </label>
      </div>
      <p className="muted">
        Top 8 ranked batters vs top 8 ranked bowlers. Each cell shows strike rate, balls faced (b), and dismissals (w). Cells under 12 balls are blank.
      </p>
      {(bats.loading || bowls.loading || grid.loading) && <Skeleton rows={5} />}
      {(bats.error || bowls.error || grid.error) && <ErrorState title="Heatmap unavailable" text={bats.error || bowls.error || grid.error} />}
      {heat}
    </GlassCard>
  )
}

export default function Compare() {
  const [f, setF] = useUrlState({ tab: 'players' })
  const tab = f.tab || 'players'
  const setTab = (t) => setF({ tab: t })

  return (
    <div className="premium-page">
      <SectionHeader eyebrow="HEAD-TO-HEAD & BENCHMARKS" title="Player & Team Comparisons" />
      <div className="tabs spaced">
        <button className={tab === 'players' ? 'active' : ''} onClick={() => setTab('players')}>Compare Players</button>
        <button className={tab === 'teams' ? 'active' : ''} onClick={() => setTab('teams')}>Compare Teams</button>
        <button className={tab === 'matrix' ? 'active' : ''} onClick={() => setTab('matrix')}>Matchup Heatmap</button>
      </div>
      {tab === 'players' && <PlayersCompare />}
      {tab === 'teams' && <TeamsCompare />}
      {tab === 'matrix' && <Matrix />}
    </div>
  )
}
