import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Bot, Calendar, MapPin, Trophy } from 'lucide-react'
import {
  ManhattanChart,
  RunDistributionChart,
  RunRateProgressionChart,
  WormChart,
} from '../components/charts.jsx'
import { PlayerAvatar, TeamBadge } from '../components/Identity.jsx'
import { Badge, EmptyState, ErrorState, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'
import { useApi } from '../services/useApi.js'
import { fmt } from '../services/format.js'

function InningsScorecard({ inn, analyticsInn }) {
  const [bvbSearch, setBvbSearch] = useState('')
  const phases = analyticsInn?.phases || []
  const bvb = (analyticsInn?.batter_vs_bowler || []).filter((row) => {
    if (!bvbSearch.trim()) return true
    const q = bvbSearch.toLowerCase()
    return row.batter.toLowerCase().includes(q) || row.bowler.toLowerCase().includes(q)
  })

  return (
    <div style={{ display: 'grid', gap: 20 }}>
      {phases.length > 0 && (
        <div>
          <h3>Phase Breakdown (Powerplay · Middle · Death)</h3>
          <div className="stats" style={{ marginBottom: 0 }}>
            {phases.map((p) => (
              <div key={p.phase} className="premium-stat-card" style={{ minHeight: 100 }}>
                <div className="section-eyebrow">{p.phase}</div>
                <div className="stat-value" style={{ fontSize: '1.5rem' }}>{p.runs}/{p.wickets}</div>
                <div className="stat-sub">
                  {p.overs} ov · RR {fmt(p.run_rate)} · {p.fours}×4, {p.sixes}×6, {p.dots} dots
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <div>
        <h3>Batting Scorecard</h3>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr><th>Batter</th><th>Dismissal</th><th>R</th><th>B</th><th>4s</th><th>6s</th><th>SR</th></tr>
            </thead>
            <tbody>
              {inn.batting.map((b) => (
                <tr key={b.player_id}>
                  <td className="player-cell">
                    <PlayerAvatar name={b.name} size={24} />
                    <Link to={`/players/${b.player_id}`}>{b.name}</Link>
                  </td>
                  <td className="muted">{b.out}</td>
                  <td><strong>{b.runs}</strong></td>
                  <td>{b.balls}</td>
                  <td>{b.fours}</td>
                  <td>{b.sixes}</td>
                  <td>{fmt(b.strike_rate)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="muted" style={{ marginTop: 10 }}>
          Extras: {inn.extras} · <strong>Total: {inn.total}/{inn.wickets}</strong> ({inn.overs} overs)
        </p>
        {inn.fall_of_wickets.length > 0 && (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 8 }}>
            <span className="muted" style={{ fontSize: '0.84rem', fontWeight: 600 }}>Fall of wickets:</span>
            {inn.fall_of_wickets.map((f) => (
              <span key={f.wicket} className="tag">
                {f.score}-{f.wicket} ({f.player}, {f.over} ov)
              </span>
            ))}
          </div>
        )}
      </div>

      <div>
        <h3>Bowling Scorecard</h3>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr><th>Bowler</th><th>O</th><th>R</th><th>W</th><th>Econ</th><th>Dots</th><th>Wd</th><th>Nb</th></tr>
            </thead>
            <tbody>
              {inn.bowling.map((b) => (
                <tr key={b.player_id}>
                  <td className="player-cell">
                    <PlayerAvatar name={b.name} size={24} />
                    <Link to={`/players/${b.player_id}`}>{b.name}</Link>
                  </td>
                  <td>{b.overs}</td>
                  <td>{b.runs}</td>
                  <td><strong>{b.wickets}</strong></td>
                  <td>{fmt(b.economy)}</td>
                  <td>{b.dots}</td>
                  <td>{b.wides}</td>
                  <td>{b.no_balls}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {inn.partnerships && inn.partnerships.length > 0 && (
        <div>
          <h3>Partnerships</h3>
          <div className="table-wrap">
            <table className="table">
              <thead><tr><th>Wicket</th><th>Batters</th><th>Runs</th><th>Balls</th><th>Share</th></tr></thead>
              <tbody>
                {inn.partnerships.map((p) => (
                  <tr key={p.wicket}>
                    <td>{p.wicket}{p.unbroken ? ' (not out)' : ''}</td>
                    <td>{p.players.join(' & ')}</td>
                    <td><strong>{p.runs}</strong></td>
                    <td>{p.balls}</td>
                    <td className="bar-cell">
                      <span style={{ width: `${Math.min(100, (p.runs / Math.max(...inn.partnerships.map((x) => x.runs), 1)) * 100)}%` }} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {analyticsInn && (
        <div className="grid-2">
          <div>
            <RunDistributionChart distribution={analyticsInn.run_distribution} />
            <p className="muted" style={{ fontSize: '0.8rem', marginTop: 6 }}>
              Spatial wagon wheel &amp; pitch-map coordinates require ball-tracking telemetry; Cricsheet scorecards record delivery outcomes shown above.
            </p>
          </div>
          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 10, marginBottom: 8, flexWrap: 'wrap' }}>
              <h4 style={{ margin: 0 }}>Batter vs Bowler Matchups (Innings)</h4>
              <input
                value={bvbSearch}
                onChange={(e) => setBvbSearch(e.target.value)}
                placeholder="Filter batter or bowler…"
                style={{ minWidth: 160, padding: '5px 9px', fontSize: '0.82rem' }}
              />
            </div>
            <div className="table-wrap" style={{ maxHeight: 250, overflowY: 'auto' }}>
              <table className="table">
                <thead><tr><th>Batter</th><th>Bowler</th><th>R (B)</th><th>SR</th><th>W</th></tr></thead>
                <tbody>
                  {bvb.slice(0, 20).map((row) => (
                    <tr key={`${row.batter_id}-${row.bowler_id}`}>
                      <td><Link to={`/players/${row.batter_id}`}>{row.batter}</Link></td>
                      <td><Link to={`/players/${row.bowler_id}`}>{row.bowler}</Link></td>
                      <td><strong>{row.runs}</strong> ({row.balls})</td>
                      <td>{fmt(row.strike_rate, 1)}</td>
                      <td>{row.dismissals}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

export default function MatchDetail() {
  const { id } = useParams()
  const match = useApi(`/matches/${id}`)
  const card = useApi(`/matches/${id}/scorecard`)
  const analytics = useApi(`/matches/${id}/analytics`)
  const [tab, setTab] = useState(0)

  if (match.loading) return <Skeleton rows={6} />
  if (match.error) return <ErrorState title="Could not load match" text={match.error} />
  const m = match.data
  const innings = card.data ? card.data.innings : []
  const analyticsInnings = analytics.data ? analytics.data.innings : []
  const activeIdx = Math.min(tab, Math.max(0, innings.length - 1))

  return (
    <div className="premium-page">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <Link to="/matches" className="ghost-button" style={{ minHeight: 34, padding: '6px 12px' }}>
          <ArrowLeft size={15} aria-hidden="true" />
          All Matches
        </Link>
        <Link
          to={`/analyst?q=${encodeURIComponent(`Summarise ${m.team1} vs ${m.team2} on ${m.match_date || ''}`)}`}
          className="gradient-button gradient-button--small"
        >
          <Bot size={15} aria-hidden="true" />
          Analyse with AiCric
        </Link>
      </div>

      <GlassCard>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginBottom: 10 }}>
          {m.match_type && <Badge tone="cyan">{m.match_type}</Badge>}
          {m.tournament && <Badge tone="purple">{m.tournament}</Badge>}
          {m.winner && (
            <Badge tone="green">
              <Trophy size={12} aria-hidden="true" /> Winner: {m.winner}
            </Badge>
          )}
        </div>

        <div className="match-head">
          <div className="match-team"><TeamBadge name={m.team1} size={50} /><span>{m.team1}</span></div>
          <span className="muted" style={{ fontWeight: 700 }}>VS</span>
          <div className="match-team"><TeamBadge name={m.team2} size={50} /><span>{m.team2}</span></div>
        </div>

        <div className="muted" style={{ display: 'flex', gap: 16, flexWrap: 'wrap', fontSize: '0.88rem', marginTop: 6 }}>
          {m.match_date && <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}><Calendar size={14} /> {m.match_date}</span>}
          {m.venue && <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}><MapPin size={14} /> {m.venue}</span>}
          {m.deliveries_count > 0 && <span>{m.deliveries_count} ball records</span>}
        </div>

        {innings.length > 0 && (
          <div className="stats" style={{ marginTop: 18, marginBottom: 0 }}>
            {innings.map((inn, i) => {
              const aInn = analyticsInnings.find((x) => x.innings === inn.innings)
              return (
                <div key={inn.innings} className="premium-stat-card" style={{ minHeight: 96 }}>
                  <div className="section-eyebrow">Innings {i + 1} · {inn.batting_team || 'Team'}</div>
                  <div className="stat-value">{inn.total}/{inn.wickets}</div>
                  <div className="stat-sub">
                    {inn.overs} overs · Run rate {aInn ? fmt(aInn.run_rate) : '—'} · Extras {inn.extras}
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </GlassCard>

      {(card.loading || analytics.loading) && <Skeleton rows={5} />}
      {card.error && <ErrorState title="Scorecard unavailable" text={card.error} />}

      {innings.length > 0 && (
        <>
          <div className="grid-2">
            <GlassCard><WormChart innings={innings} /></GlassCard>
            <GlassCard><ManhattanChart innings={innings} /></GlassCard>
          </div>

          {analyticsInnings.length > 0 && (
            <GlassCard>
              <RunRateProgressionChart innings={analyticsInnings} />
            </GlassCard>
          )}

          <GlassCard>
            <SectionHeader
              eyebrow="INNINGS DEEP DIVE"
              title="Scorecard, Phases & Matchups"
              action={
                <div className="tabs">
                  {innings.map((inn, i) => (
                    <button key={inn.innings} className={activeIdx === i ? 'active' : ''} onClick={() => setTab(i)}>
                      {inn.batting_team || `Innings ${i + 1}`}
                    </button>
                  ))}
                </div>
              }
            />
            <InningsScorecard
              inn={innings[activeIdx]}
              analyticsInn={analyticsInnings.find((x) => x.innings === innings[activeIdx].innings)}
            />
          </GlassCard>
        </>
      )}

      {!card.loading && innings.length === 0 && (
        <EmptyState title="No ball-by-ball scorecard" text="This match has metadata only without delivery records." />
      )}
    </div>
  )
}
