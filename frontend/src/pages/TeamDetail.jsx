import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Award, Bot, Shield, TrendingUp } from 'lucide-react'
import { PhaseCompare } from '../components/charts.jsx'
import { PlayerAvatar, TeamBadge } from '../components/Identity.jsx'
import Squad from '../components/Squad.jsx'
import StatCard from '../components/StatCard.jsx'
import { EmptyState, ErrorState, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'
import { qs } from '../services/api.js'
import { useUrlState } from '../services/useUrlState.js'
import { useApi } from '../services/useApi.js'
import { fmt, pct, SEASONS } from '../services/format.js'

export default function TeamDetail() {
  const { id } = useParams()
  const [f, setF] = useUrlState({ season: '' })
  const season = f.season
  const setSeason = (v) => setF({ season: v })
  const { data: t, error, loading } = useApi(`/teams/${id}/profile${qs({ season })}`)

  return (
    <div className="premium-page">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <Link to="/teams" className="ghost-button" style={{ minHeight: 34, padding: '6px 12px' }}>
          <ArrowLeft size={15} aria-hidden="true" />
          All Teams
        </Link>
        {t && (
          <Link
            to={`/analyst?q=${encodeURIComponent(`Analyse ${t.team.name} overall performance and phase run rates`)}`}
            className="gradient-button gradient-button--small"
          >
            <Bot size={15} aria-hidden="true" />
            AI Team Insights
          </Link>
        )}
      </div>

      <GlassCard>
        <div className="player-head" style={{ marginBottom: 0 }}>
          {t && <TeamBadge name={t.team.name} size={68} />}
          <div style={{ flex: 1 }}>
            <h1>{t ? t.team.name : 'Team Profile'}</h1>
            {t && t.former_names && t.former_names.length > 0 && (
              <p className="muted aka">Formerly: {t.former_names.join(', ')}</p>
            )}
          </div>
          <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
            Season
            <select value={season} onChange={(e) => setSeason(e.target.value)}>
              <option value="">All seasons</option>
              {SEASONS.map((y) => <option key={y} value={y}>{y}</option>)}
            </select>
          </label>
        </div>
      </GlassCard>

      {loading && <Skeleton rows={5} />}
      {error && <ErrorState title="Could not load team profile" text={error} />}
      {t && t.played === 0 && (
        <EmptyState title="No matches found" text={`No matches recorded for ${t.team.name}${season ? ` in ${season}` : ''}.`} />
      )}

      {t && t.played > 0 && (
        <>
          <div className="stats" style={{ marginBottom: 0 }}>
            <StatCard icon={Shield} label="Played" value={t.played} />
            <StatCard icon={Award} label="Won" value={t.won} />
            <StatCard label="Lost" value={t.lost} />
            <StatCard icon={TrendingUp} label="Win rate" value={pct(t.win_pct)} />
            <StatCard label="Win rate batting first" value={pct(t.batting_first.win_pct)} />
            <StatCard label="Win rate chasing" value={pct(t.chasing.win_pct)} />
          </div>

          <GlassCard>
            <SectionHeader eyebrow="RECENT FORM" title="Last Matches (Oldest → Newest)" />
            <div className="form-chips">
              {t.form.map((item) => (
                <Link
                  key={item.match_id}
                  to={`/matches/${item.match_id}`}
                  className={`chip chip-${item.result}`}
                  title={`${item.date || ''} vs ${item.opponent}`}
                >
                  {item.result}
                </Link>
              ))}
            </div>
          </GlassCard>

          <div className="grid-2">
            <GlassCard>
              <PhaseCompare batting={t.phases.batting_runs_per_over} bowling={t.phases.bowling_runs_per_over} />
            </GlassCard>
            <GlassCard>
              <SectionHeader eyebrow="HEAD-TO-HEAD" title="Record vs Opponents" />
              <div className="table-wrap" style={{ maxHeight: 300, overflowY: 'auto' }}>
                <table className="table">
                  <thead><tr><th>Opponent</th><th>Played</th><th>Won</th><th>Win rate</th></tr></thead>
                  <tbody>
                    {t.vs_opponents.map((o) => (
                      <tr key={o.opponent_id}>
                        <td><Link to={`/teams/${o.opponent_id}`}>{o.opponent}</Link></td>
                        <td>{o.played}</td>
                        <td>{o.won}</td>
                        <td>{pct(o.win_pct)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </GlassCard>
          </div>

          <Squad teamId={id} season={season} />

          <div className="grid-2">
            <GlassCard>
              <SectionHeader eyebrow="BATTING LEADERS" title="Top Run Scorers" />
              <div className="table-wrap">
                <table className="table">
                  <thead><tr><th>Player</th><th>Runs</th><th>SR</th></tr></thead>
                  <tbody>
                    {t.top_batters.map((p) => (
                      <tr key={p.player_id}>
                        <td className="player-cell"><PlayerAvatar name={p.name} size={26} /><Link to={`/players/${p.player_id}`}>{p.name}</Link></td>
                        <td><strong>{p.runs}</strong></td>
                        <td>{fmt(p.strike_rate)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </GlassCard>
            <GlassCard>
              <SectionHeader eyebrow="BOWLING LEADERS" title="Top Wicket Takers" />
              <div className="table-wrap">
                <table className="table">
                  <thead><tr><th>Player</th><th>Wkts</th><th>Econ</th></tr></thead>
                  <tbody>
                    {t.top_bowlers.map((p) => (
                      <tr key={p.player_id}>
                        <td className="player-cell"><PlayerAvatar name={p.name} size={26} /><Link to={`/players/${p.player_id}`}>{p.name}</Link></td>
                        <td><strong>{p.wickets}</strong></td>
                        <td>{fmt(p.economy)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </GlassCard>
          </div>
        </>
      )}
    </div>
  )
}
