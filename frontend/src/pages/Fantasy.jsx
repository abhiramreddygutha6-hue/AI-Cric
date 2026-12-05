import { useApi } from '../services/useApi.js'
import { Badge, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'

export default function Fantasy() {
  const { data, error, loading } = useApi('/fantasy/picks?limit=10')
  return (
    <div className="premium-page">
      <SectionHeader eyebrow="HISTORICAL FORM" title="Fantasy Insights" />
      {loading && <Skeleton rows={5} />}
      {error && <div className="error-state">{error}</div>}
      {data && (
        <>
          <p className="muted">{data.note}</p>
          <div className="records-grid">
            <GlassCard>
              <Badge tone="cyan">Batter form</Badge>
              <h2>Value Picks</h2>
              <ol className="record-list">
                {data.batter_picks.map((row) => (
                  <li key={row.player_id}><span>{row.name}</span><strong>{row.runs_per_ball} RPB</strong></li>
                ))}
              </ol>
            </GlassCard>
            <GlassCard>
              <Badge tone="purple">Bowler form</Badge>
              <h2>Captain Options</h2>
              <ol className="record-list">
                {data.bowler_picks.map((row) => (
                  <li key={row.player_id}><span>{row.name}</span><strong>{row.wickets_per_ball} WPB</strong></li>
                ))}
              </ol>
            </GlassCard>
          </div>
        </>
      )}
    </div>
  )
}
