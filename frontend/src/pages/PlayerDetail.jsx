import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Award, Bot, Flame, Target, TrendingUp } from 'lucide-react'
import MatchupTable from '../components/MatchupTable.jsx'
import { RadarProfile } from '../components/charts.jsx'
import { PlayerAvatar, RoleBadge } from '../components/Identity.jsx'
import PhaseChart from '../components/PhaseChart.jsx'
import Overseas from '../components/Overseas.jsx'
import PlayerExtras from '../components/PlayerExtras.jsx'
import PlayerTeams from '../components/PlayerTeams.jsx'
import StatCard from '../components/StatCard.jsx'
import { Badge, EmptyState, ErrorState, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'
import { qs } from '../services/api.js'
import { useUrlState } from '../services/useUrlState.js'
import { useApi } from '../services/useApi.js'
import { fmt, pct, SEASONS } from '../services/format.js'

export default function PlayerDetail() {
  const { id } = useParams()
  const [f, setF] = useUrlState({ season: '' })
  const season = f.season
  const setSeason = (v) => setF({ season: v })

  const player = useApi(`/players/${id}`)
  const bowl = useApi(`/stats/bowlers/${id}${qs({ season })}`)
  const bat = useApi(`/stats/batters/${id}${qs({ season })}`)
  const bowlM = useApi(`/matchups/bowler/${id}${qs({ limit: 10, season })}`)
  const profile = useApi(`/players/${id}/profile`)
  const batM = useApi(`/matchups/batter/${id}${qs({ limit: 10, season })}`)

  if (player.loading) return <Skeleton rows={6} />
  if (player.error) return <ErrorState title="Could not load player" text={player.error} />

  const b = bowl.data && bowl.data.overall
  const t = bat.data && bat.data.overall
  const hasBowling = b && b.balls > 0
  const hasBatting = t && t.balls > 0

  return (
    <div className="premium-page">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <Link to="/players" className="ghost-button" style={{ minHeight: 34, padding: '6px 12px' }}>
          <ArrowLeft size={15} aria-hidden="true" />
          All Players
        </Link>
        <Link
          to={`/analyst?q=${encodeURIComponent(`How is ${player.data.name} performing across phases?`)}`}
          className="gradient-button gradient-button--small"
        >
          <Bot size={15} aria-hidden="true" />
          AI Player Analysis
        </Link>
      </div>

      <GlassCard>
        <div className="player-head" style={{ marginBottom: 0 }}>
          <PlayerAvatar name={player.data.name} size={78} />
          <div style={{ flex: 1 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <h1>{player.data.name}<Overseas show={player.data.is_overseas === true} size={20} /></h1>
              {profile.data?.role && <RoleBadge role={profile.data.role} />}
            </div>
            {player.data.short_name && player.data.short_name !== player.data.name && (
              <p className="muted aka">Scorecard alias: {player.data.short_name}</p>
            )}
            {profile.data?.role && (
              <p className="muted" style={{ fontSize: '0.88rem' }}>
                {[profile.data.role.batting_role, profile.data.role.bowling_role].filter(Boolean).join(' · ') || 'Role telemetry'}
              </p>
            )}
            {player.data.photo_url && player.data.photo_credit && (
              <p className="muted aka">
                Photo: <a href={player.data.photo_credit} target="_blank" rel="noreferrer">Wikimedia Commons</a>
              </p>
            )}
          </div>
          <div>
            <label style={{ display: 'flex', flexDirection: 'column', gap: 4, fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
              Season filter
              <select value={season} onChange={(e) => setSeason(e.target.value)}>
                <option value="">All seasons</option>
                {SEASONS.map((y) => <option key={y} value={y}>{y}</option>)}
              </select>
            </label>
          </div>
        </div>
      </GlassCard>

      {profile.data && (profile.data.batting || profile.data.bowling) && (
        <GlassCard>
          <SectionHeader eyebrow="PERCENTILE INTELLIGENCE" title="Career Efficiency Profile" />
          <p className="muted" style={{ marginTop: 0 }}>
            Percentile scores compared with players who faced or bowled 120+ balls. 50 is average; higher is better on every axis.
          </p>
          <div className="grid-2">
            {profile.data.batting && (
              <RadarProfile
                title={`Batting: Rank #${profile.data.batting.rank} · Score ${fmt(profile.data.batting.score)}`}
                components={profile.data.batting.components}
                color="#29C9D8"
              />
            )}
            {profile.data.bowling && (
              <RadarProfile
                title={`Bowling: Rank #${profile.data.bowling.rank} · Score ${fmt(profile.data.bowling.score)}`}
                components={profile.data.bowling.components}
                color="#9B6CFF"
              />
            )}
          </div>
        </GlassCard>
      )}

      {(bowl.loading || bat.loading) && <Skeleton rows={5} />}
      {(bowl.error || bat.error) && <ErrorState title="Stats unavailable" text={bowl.error || bat.error} />}
      {!bowl.loading && !bat.loading && !hasBowling && !hasBatting && (
        <EmptyState
          title="No match stats for this filter"
          text={`No bowling or batting deliveries found for ${player.data.name}${season ? ` in ${season}` : ''}.`}
        />
      )}

      {hasBatting && (
        <GlassCard>
          <SectionHeader eyebrow="BATTING TELEMETRY" title="Batting Statistics" />
          <div className="stats">
            <StatCard icon={TrendingUp} label="Innings" value={t.innings} />
            <StatCard icon={Award} label="Runs" value={t.runs.toLocaleString()} />
            <StatCard label="Average" value={fmt(t.average)} />
            <StatCard icon={Flame} label="Strike rate" value={fmt(t.strike_rate)} />
            <StatCard label="Highest" value={fmt(t.highest_score)} />
            <StatCard label="50s / 100s" value={`${t.fifties} / ${t.hundreds}`} />
            <StatCard label="4s / 6s" value={`${t.fours} / ${t.sixes}`} />
            <StatCard label="Dot ball %" value={pct(t.dot_ball_pct)} />
            <StatCard label="Boundary %" value={pct(t.boundary_pct)} />
            <StatCard label="Not outs" value={fmt(t.not_outs)} />
          </div>
          <div className="grid-2">
            <PhaseChart byPhase={bat.data.by_phase} metric="strike_rate" label="Strike rate by phase" color="#29C9D8" />
            <PhaseChart byPhase={bat.data.by_phase} metric="runs" label="Runs by phase" color="#5478FF" />
          </div>
          {Object.keys(t.dismissals_by_kind).length > 0 && (
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 12 }}>
              <span className="muted" style={{ fontSize: '0.84rem', fontWeight: 600 }}>Dismissal breakdown:</span>
              {Object.entries(t.dismissals_by_kind)
                .sort((a, c) => c[1] - a[1])
                .map(([k, v]) => <Badge key={k} tone="purple">{k}: {v}</Badge>)}
            </div>
          )}
        </GlassCard>
      )}

      {hasBowling && (
        <GlassCard>
          <SectionHeader eyebrow="BOWLING TELEMETRY" title="Bowling Statistics" />
          <div className="stats">
            <StatCard icon={Target} label="Overs" value={b.overs} />
            <StatCard icon={Award} label="Wickets" value={b.wickets} />
            <StatCard label="Economy" value={fmt(b.economy)} />
            <StatCard label="Average" value={fmt(b.average)} />
            <StatCard label="Strike rate" value={fmt(b.strike_rate)} />
            <StatCard label="Dot ball %" value={pct(b.dot_ball_pct)} />
            <StatCard label="Boundary %" value={pct(b.boundary_pct)} />
            <StatCard label="Wides / no-balls" value={`${b.wides} / ${b.no_balls}`} />
          </div>
          <div className="grid-2">
            <PhaseChart byPhase={bowl.data.by_phase} metric="economy" label="Economy by phase" color="#FF647C" />
            <PhaseChart byPhase={bowl.data.by_phase} metric="wickets" label="Wickets by phase" color="#35D39A" />
          </div>
        </GlassCard>
      )}

      <PlayerTeams id={id} />
      <PlayerExtras id={id} hasBatting={!!hasBatting} hasBowling={!!hasBowling} bat={bat.data} bowl={bowl.data} />

      {hasBowling && <MatchupTable title="Most faced batters" opponentLabel="Batter" rows={bowlM.data} />}
      {hasBatting && <MatchupTable title="Most faced bowlers" opponentLabel="Bowler" rows={batM.data} />}
    </div>
  )
}
