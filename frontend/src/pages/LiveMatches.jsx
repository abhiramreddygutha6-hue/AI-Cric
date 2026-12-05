import { Link } from 'react-router-dom'
import Status from '../components/Status.jsx'
import { Badge, EmptyState, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'
import { useApi } from '../services/useApi.js'

export default function LiveMatches() {
  const { data, error, loading } = useApi('/live')
  return (
    <div className="premium-page">
      <SectionHeader eyebrow="REAL-TIME FEED" title="Live Matches" action="Refresh" />
      {loading && <Skeleton rows={4} />}
      {error && <Status error={error} />}
      {data && data.matches?.length === 0 && (
        <EmptyState
          title={data.message || 'No live matches right now'}
          text="Live scores are only shown when the configured cricket provider returns real match data."
          action="View historical matches"
          to="/matches"
        />
      )}
      {data?.matches?.length > 0 && (
        <div className="live-grid">
          {data.matches.map((match) => (
            <GlassCard className="live-match-card" key={match.id || match.name}>
              <div className="live-card-top">
                <Badge tone="live">LIVE</Badge>
                <span className="muted">{match.matchType || 'Cricket'}</span>
              </div>
              <h2>{match.name || match.teams?.join(' vs ') || 'Live match'}</h2>
              {match.venue && <p className="muted">{match.venue}</p>}
              <div className="live-scores">
                {(match.scores || []).map((score, index) => (
                  <div key={`${score.team}-${index}`}>
                    <strong>{score.team || 'Team'}</strong>
                    <span>{score.runs ?? '–'}/{score.wickets ?? '–'} <small>{score.overs ? `(${score.overs})` : ''}</small></span>
                  </div>
                ))}
              </div>
              <p className="muted">{match.status || 'Status unavailable'}</p>
              {match.id && <Link className="gradient-button" to="/matches">View Match</Link>}
            </GlassCard>
          ))}
        </div>
      )}
    </div>
  )
}
