import { Link } from 'react-router-dom'
import { TeamBadge } from '../components/Identity.jsx'
import { EmptyState, ErrorState, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'
import { getTeamLogo } from '../data/teamLogos.js'
import { useApi } from '../services/useApi.js'
import { CURRENT_IPL, FORMER_IPL } from '../services/teams.js'

function teamName(team) {
  return typeof team?.name === 'string' && team.name.trim() ? team.name.trim() : 'Unknown team'
}

function Group({ eyebrow, title, note, teams }) {
  if (!teams.length) return null
  return (
    <GlassCard>
      <SectionHeader eyebrow={eyebrow} title={title} />
      {note && <p className="muted" style={{ marginTop: 0 }}>{note}</p>}
      <div className="team-grid">
        {teams.map((team, index) => {
          const name = teamName(team)
          const titles = getTeamLogo(null, name)?.titles || []
          return (
            <Link
              key={team.id ?? `${title}-${name}-${index}`}
              to={team.id == null ? '/teams' : `/teams/${team.id}`}
              className="team-tile"
            >
              <TeamBadge name={name} size={46} />
              <span className="team-tile-copy">
                <span>{name}</span>
                {titles.length > 0 && (
                  <span className="team-title-summary" title={`IPL title years: ${titles.join(', ')}`}>
                    <span className="team-title-stars" aria-hidden="true">{'★'.repeat(titles.length)}</span>
                    <span className="team-title-years">{titles.join(', ')}</span>
                  </span>
                )}
              </span>
            </Link>
          )
        })}
      </div>
    </GlassCard>
  )
}

export default function Teams() {
  const { data, error, loading } = useApi('/teams?limit=300')
  const all = data || []
  const current = CURRENT_IPL.map((n) => all.find((t) => teamName(t) === n)).filter(Boolean)
  const former = FORMER_IPL.map((n) => all.find((t) => teamName(t) === n)).filter(Boolean)
  const known = new Set([...CURRENT_IPL, ...FORMER_IPL])
  const other = all.filter((t) => !known.has(teamName(t)))

  return (
    <div className="premium-page">
      <SectionHeader
        eyebrow="FRANCHISE INTELLIGENCE"
        title="Teams & Squads"
        action="Compare Teams"
        to="/compare?tab=teams"
      />
      {loading && <Skeleton rows={4} />}
      {error && <ErrorState title="Teams unavailable" text={error} />}
      {data && data.length === 0 && (
        <EmptyState title="No teams yet" text="Import match scorecards to populate teams." to="/upload" action="Import Scorecard" />
      )}
      <Group
        eyebrow="ACTIVE FRANCHISES"
        title="Current IPL Teams"
        note="Renamed franchises (e.g. Delhi Daredevils → Delhi Capitals) are unified under their current identity."
        teams={current}
      />
      <Group
        eyebrow="ARCHIVE"
        title="Former IPL Teams"
        note="Franchises that no longer compete; Deccan Chargers and Sunrisers Hyderabad remain separate."
        teams={former}
      />
      <Group eyebrow="OTHER" title="Other Teams" teams={other} />
    </div>
  )
}
