import { useApi } from '../services/useApi.js'
import { Badge, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'

export default function Records() {
  const { data, error, loading } = useApi('/records?limit=10')
  return (
    <div className="premium-page">
      <SectionHeader eyebrow="HISTORICAL DATA" title="Series & Records" />
      {loading && <Skeleton rows={5} />}
      {error && <div className="error-state">{error}</div>}
      {data && (
        <div className="records-grid">
          <GlassCard>
            <Badge tone="cyan">CONFIRMED RESULT</Badge>
            <h2>Top Run Scorers</h2>
            <ol className="record-list">
              {data.top_run_scorers.map((row) => (
                <li key={row.player_id}><span>{row.name}</span><strong>{row.runs}</strong></li>
              ))}
            </ol>
          </GlassCard>
          <GlassCard>
            <Badge tone="purple">CONFIRMED RESULT</Badge>
            <h2>Top Wicket Takers</h2>
            <ol className="record-list">
              {data.top_wicket_takers.map((row) => (
                <li key={row.player_id}><span>{row.name}</span><strong>{row.wickets}</strong></li>
              ))}
            </ol>
          </GlassCard>
        </div>
      )}
    </div>
  )
}
