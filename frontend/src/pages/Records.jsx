import { Link } from 'react-router-dom'
import { useApi } from '../services/useApi.js'
import { Badge, EmptyState, ErrorState, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'
import { PlayerAvatar } from '../components/Identity.jsx'

export default function Records() {
  const { data, error, loading } = useApi('/records?limit=15')
  return (
    <div className="premium-page">
      <SectionHeader eyebrow="HISTORICAL TELEMETRY" title="Series &amp; Career Records" />
      {loading && <Skeleton rows={5} />}
      {error && <ErrorState title="Records unavailable" text={error} />}
      {data && (
        <div className="records-grid">
          <GlassCard>
            <Badge tone="cyan">VERIFIED DELIVERIES</Badge>
            <h2 style={{ marginTop: 8 }}>Top Run Scorers</h2>
            <ol className="record-list">
              {data.top_run_scorers.map((row) => (
                <li key={row.player_id}>
                  <Link to={`/players/${row.player_id}`} className="player-cell">
                    <PlayerAvatar name={row.name} size={26} />
                    <span>{row.name}</span>
                  </Link>
                  <strong>{row.runs.toLocaleString()}</strong>
                </li>
              ))}
            </ol>
          </GlassCard>
          <GlassCard>
            <Badge tone="purple">VERIFIED DELIVERIES</Badge>
            <h2 style={{ marginTop: 8 }}>Top Wicket Takers</h2>
            {data.top_wicket_takers?.length ? (
              <ol className="record-list">
                {data.top_wicket_takers.map((row) => (
                  <li key={row.player_id}>
                    <Link to={`/players/${row.player_id}`} className="player-cell">
                      <PlayerAvatar name={row.name} size={26} />
                      <span>{row.name}</span>
                    </Link>
                    <strong>{Number.isFinite(row.wickets) ? row.wickets.toLocaleString() : '—'}</strong>
                  </li>
                ))}
              </ol>
            ) : (
              <EmptyState title="No wicket data" text="Import match scorecards to calculate credited wickets." />
            )}
          </GlassCard>
        </div>
      )}
    </div>
  )
}
