import { Link } from 'react-router-dom'
import { useApi } from '../services/useApi.js'
import { Badge, ErrorState, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'
import { PlayerAvatar } from '../components/Identity.jsx'

export default function Fantasy() {
  const { data, error, loading } = useApi('/fantasy/picks?limit=12')
  return (
    <div className="premium-page">
      <SectionHeader eyebrow="AI INSIGHTS · HISTORICAL FORM" title="Fantasy &amp; Value Insights" />
      {loading && <Skeleton rows={5} />}
      {error && <ErrorState title="Insights unavailable" text={error} />}
      {data && (
        <>
          <p className="muted" style={{ margin: 0 }}>{data.note}</p>
          <div className="records-grid">
            <GlassCard>
              <Badge tone="cyan">RUNS PER 100 BALLS</Badge>
              <h2 style={{ marginTop: 8 }}>High-Impact Batters</h2>
              <ol className="record-list">
                {data.batter_picks.map((row) => (
                  <li key={row.player_id}>
                    <Link to={`/players/${row.player_id}`} className="player-cell">
                      <PlayerAvatar name={row.name} size={26} />
                      <span>{row.name}</span>
                    </Link>
                    <strong>{row.runs_per_ball} RPB</strong>
                  </li>
                ))}
              </ol>
            </GlassCard>
            <GlassCard>
              <Badge tone="purple">WICKETS PER 100 BALLS</Badge>
              <h2 style={{ marginTop: 8 }}>Strike Bowlers</h2>
              <ol className="record-list">
                {data.bowler_picks.map((row) => (
                  <li key={row.player_id}>
                    <Link to={`/players/${row.player_id}`} className="player-cell">
                      <PlayerAvatar name={row.name} size={26} />
                      <span>{row.name}</span>
                    </Link>
                    <strong>{row.wickets_per_ball} WPB</strong>
                  </li>
                ))}
              </ol>
            </GlassCard>
          </div>
        </>
      )}
    </div>
  )
}
