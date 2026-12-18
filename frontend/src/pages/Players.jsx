import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Search, Users } from 'lucide-react'
import { PlayerAvatar } from '../components/Identity.jsx'
import ScoreRing from '../components/ScoreRing.jsx'
import { Badge, EmptyState, ErrorState, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'
import { qs } from '../services/api.js'
import { useApi } from '../services/useApi.js'
import { fmt } from '../services/format.js'

export default function Players() {
  const [text, setText] = useState('')
  const [search, setSearch] = useState('')

  useEffect(() => {
    const t = setTimeout(() => setSearch(text.trim()), 260)
    return () => clearTimeout(t)
  }, [text])

  const activeSearch = search.length >= 2
  const { data, error, loading } = useApi(activeSearch ? `/players${qs({ search, limit: 60 })}` : null)
  const topBatters = useApi(!activeSearch ? '/rankings/batters?limit=8' : null)
  const topBowlers = useApi(!activeSearch ? '/rankings/bowlers?limit=8' : null)

  return (
    <div className="premium-page">
      <SectionHeader
        eyebrow="PLAYER INTELLIGENCE"
        title="Players Directory"
        action="Compare Players"
        to="/compare"
      />

      <div className="filters">
        <label style={{ flex: '1 1 280px' }}>
          Search players by name (Cricsheet format, e.g. V Kohli, JJ Bumrah)
          <div className="gsearch-input-wrap">
            <Search className="gsearch-icon" size={16} aria-hidden="true" />
            <input
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="Type at least 2 characters…"
              style={{ width: '100%', paddingLeft: 36 }}
              autoFocus
            />
          </div>
        </label>
        <Link to="/roles" className="ghost-button">Browse by Role</Link>
        <Link to="/rankings" className="ghost-button">Full Rankings</Link>
      </div>

      {activeSearch ? (
        <GlassCard>
          <SectionHeader eyebrow="SEARCH RESULTS" title={`Matches for “${search}”`} />
          {loading && <Skeleton rows={4} />}
          {error && <ErrorState title="Search failed" text={error} />}
          {data && data.length === 0 && (
            <EmptyState title="No players found" text="Try another spelling or last name (for example “Sharma” or “Rashid”)." />
          )}
          {data && data.length > 0 && (
            <div className="team-grid">
              {data.map((p) => (
                <Link key={p.id} to={`/players/${p.id}`} className="team-tile">
                  <PlayerAvatar name={p.name} size={40} />
                  <div className="team-tile-copy">
                    <span>{p.name}</span>
                    {p.short_name && p.short_name !== p.name && (
                      <span className="muted" style={{ fontSize: '0.76rem' }}>{p.short_name}</span>
                    )}
                  </div>
                </Link>
              ))}
            </div>
          )}
        </GlassCard>
      ) : (
        <div className="grid-2">
          <GlassCard>
            <SectionHeader eyebrow="TOP EFFICIENCY" title="Featured Batters" action="Rankings" to="/rankings?kind=batters" />
            {topBatters.loading && <Skeleton rows={5} />}
            {topBatters.error && <ErrorState title="Batters unavailable" text={topBatters.error} />}
            {topBatters.data?.map((r, i) => (
              <Link className="ranking-row" to={`/players/${r.player_id}`} key={r.player_id}>
                <span className="ranking-position">#{i + 1}</span>
                <PlayerAvatar name={r.name} size={36} />
                <div style={{ minWidth: 0 }}>
                  <div className="ranking-name">{r.name}</div>
                  <div className="ranking-meta">{r.stats.runs} runs · SR {fmt(r.stats.strike_rate)}</div>
                </div>
                <ScoreRing score={r.score} size={38} />
              </Link>
            ))}
          </GlassCard>

          <GlassCard>
            <SectionHeader eyebrow="TOP EFFICIENCY" title="Featured Bowlers" action="Rankings" to="/rankings?kind=bowlers" />
            {topBowlers.loading && <Skeleton rows={5} />}
            {topBowlers.error && <ErrorState title="Bowlers unavailable" text={topBowlers.error} />}
            {topBowlers.data?.map((r, i) => (
              <Link className="ranking-row" to={`/players/${r.player_id}`} key={r.player_id}>
                <span className="ranking-position">#{i + 1}</span>
                <PlayerAvatar name={r.name} size={36} />
                <div style={{ minWidth: 0 }}>
                  <div className="ranking-name">{r.name}</div>
                  <div className="ranking-meta">{r.stats.wickets} wkts · Econ {fmt(r.stats.economy)}</div>
                </div>
                <ScoreRing score={r.score} size={38} />
              </Link>
            ))}
          </GlassCard>
        </div>
      )}
    </div>
  )
}
