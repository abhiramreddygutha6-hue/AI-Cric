import { Link } from 'react-router-dom'
import { AlertTriangle, Shield, Target, UserCheck, Users } from 'lucide-react'
import { PlayerAvatar, RoleBadge } from '../components/Identity.jsx'
import ExportCsv from '../components/ExportCsv.jsx'
import StatCard from '../components/StatCard.jsx'
import { EmptyState, ErrorState, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'
import { useUrlState } from '../services/useUrlState.js'
import { qs } from '../services/api.js'
import { useApi } from '../services/useApi.js'

export default function Roles() {
  const [f, setF] = useUrlState({ type: '', review: '', search: '' })
  const { type, search } = f
  const review = f.review === 'true'
  const setType = (v) => setF({ type: v })
  const setReview = (v) => setF({ review: v ? 'true' : '' })
  const setSearch = (v) => setF({ search: v })
  const { data, error, loading } = useApi(`/roles${qs({ type, review: review ? 'true' : '', search: search.trim(), limit: 150 })}`)
  const c = data ? data.counts : {}

  return (
    <div className="premium-page">
      <SectionHeader eyebrow="USAGE CLASSIFICATION" title="Player Roles" />
      <p className="lede">
        Roles are derived automatically from balls faced (150+ for batters), balls bowled (180+ for bowlers), batting entry position, and bowling phase usage. Borderline players are flagged for review.
      </p>

      {data && (
        <div className="stats" style={{ marginBottom: 4 }}>
          <StatCard icon={Users} label="All-rounders" value={c['all-rounder'] || 0} />
          <StatCard icon={UserCheck} label="Batters" value={c.batter || 0} />
          <StatCard icon={Target} label="Bowlers" value={c.bowler || 0} />
          <StatCard icon={AlertTriangle} label="Needs review" value={c.needs_review || 0} />
        </div>
      )}

      <div className="filters">
        <label>Role type
          <select value={type} onChange={(e) => setType(e.target.value)}>
            <option value="">All roles</option>
            <option value="all-rounder">All-rounders</option>
            <option value="batter">Batters</option>
            <option value="bowler">Bowlers</option>
            <option value="unclassified">Not enough data</option>
          </select>
        </label>
        <label>Search player
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="e.g. Jadeja" />
        </label>
        <label className="check">
          <input type="checkbox" checked={review} onChange={(e) => setReview(e.target.checked)} /> Needs review only
        </label>
      </div>

      <GlassCard>
        {loading && <Skeleton rows={5} />}
        {error && <ErrorState title="Could not load roles" text={error} />}
        {data && data.players.length === 0 && <EmptyState title="No matching players" text="Adjust the role filter or search text." />}
        {data && data.players.length > 0 && (
          <div className="table-wrap">
            <ExportCsv
              filename="aicric-player-roles.csv"
              headers={['Player', 'Role', 'Batting role', 'Bowling role', 'Balls faced', 'Balls bowled', 'Why flagged']}
              rows={data.players.map((p) => [p.name, p.label, p.batting_role, p.bowling_role, p.balls_faced, p.balls_bowled, p.reasons.join('; ')])}
            />
            <table className="table">
              <thead>
                <tr><th>Player</th><th>Role</th><th>Batting</th><th>Bowling</th><th>Balls faced</th><th>Balls bowled</th><th>Flags</th></tr>
              </thead>
              <tbody>
                {data.players.map((p) => (
                  <tr key={p.player_id}>
                    <td className="player-cell"><PlayerAvatar name={p.name} size={28} /><Link to={`/players/${p.player_id}`}>{p.name}</Link></td>
                    <td><RoleBadge role={p} /></td>
                    <td>{p.batting_role || '–'}</td>
                    <td>{p.bowling_role || '–'}</td>
                    <td>{p.balls_faced}</td>
                    <td>{p.balls_bowled}</td>
                    <td className="muted">{p.reasons.join('; ') || '–'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </GlassCard>
    </div>
  )
}
