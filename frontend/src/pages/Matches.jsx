import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Calendar, Filter, MapPin, Trophy } from 'lucide-react'
import { TeamBadge } from '../components/Identity.jsx'
import ExportCsv from '../components/ExportCsv.jsx'
import { Badge, EmptyState, ErrorState, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'
import { useUrlState } from '../services/useUrlState.js'
import { qs } from '../services/api.js'
import { useApi } from '../services/useApi.js'

const PAGE = 25

export default function Matches() {
  const [f, setF] = useUrlState({ team: '', tournament: '', match_type: '', season: '', offset: '0' })
  const [form, setForm] = useState({
    team: f.team,
    tournament: f.tournament,
    match_type: f.match_type,
    season: f.season,
  })
  const applied = {
    team: f.team,
    tournament: f.tournament,
    match_type: f.match_type,
    season: f.season,
  }
  const offset = Number(f.offset)
  const setOffset = (n) => setF({ offset: n })

  const filtersMeta = useApi('/matches/filters')
  const { data, error, loading } = useApi(`/matches${qs({ ...applied, limit: PAGE, offset })}`)

  function submit(e) {
    e.preventDefault()
    setF({
      team: form.team.trim(),
      tournament: form.tournament.trim(),
      match_type: form.match_type,
      season: form.season,
      offset: 0,
    })
  }

  function resetFilters() {
    const empty = { team: '', tournament: '', match_type: '', season: '' }
    setForm(empty)
    setF({ ...empty, offset: 0 })
  }

  return (
    <div className="premium-page">
      <SectionHeader
        eyebrow="MATCH INTELLIGENCE"
        title="Match Analytics & Scorecards"
        action="Import Scorecard"
        to="/upload"
      />

      <form className="filters" onSubmit={submit}>
        <label>
          Team
          <input
            value={form.team}
            onChange={(e) => setForm({ ...form, team: e.target.value })}
            placeholder="e.g. Mumbai Indians"
          />
        </label>
        <label>
          Tournament
          <select value={form.tournament} onChange={(e) => setForm({ ...form, tournament: e.target.value })}>
            <option value="">All tournaments</option>
            {(filtersMeta.data?.tournaments || []).map((t) => (
              <option key={t} value={t}>{t}</option>
            ))}
          </select>
        </label>
        <label>
          Format
          <select value={form.match_type} onChange={(e) => setForm({ ...form, match_type: e.target.value })}>
            <option value="">All formats</option>
            {(filtersMeta.data?.formats || ['T20', 'ODI', 'Test']).map((fmt) => (
              <option key={fmt} value={fmt}>{fmt}</option>
            ))}
          </select>
        </label>
        <label>
          Season
          <select value={form.season} onChange={(e) => setForm({ ...form, season: e.target.value })}>
            <option value="">All seasons</option>
            {(filtersMeta.data?.seasons || []).map((yr) => (
              <option key={yr} value={yr}>{yr}</option>
            ))}
          </select>
        </label>
        <button type="submit" className="gradient-button gradient-button--small">
          <Filter size={14} aria-hidden="true" />
          Apply
        </button>
        {(f.team || f.tournament || f.match_type || f.season) && (
          <button type="button" className="ghost-button" onClick={resetFilters}>Clear</button>
        )}
      </form>

      <GlassCard>
        {loading && <Skeleton rows={6} />}
        {error && <ErrorState title="Could not load matches" text={error} />}
        {data && data.length === 0 && (
          <EmptyState
            title="No matches found"
            text="Try clearing filters or import a match scorecard CSV."
            action="Import Scorecard"
            to="/upload"
          />
        )}
        {data && data.length > 0 && (
          <div className="table-wrap">
            <ExportCsv
              filename="aicric-matches.csv"
              headers={['Date', 'Format', 'Team 1', 'Team 2', 'Venue', 'Winner', 'Tournament']}
              rows={data.map((m) => [m.match_date, m.match_type, m.team1, m.team2, m.venue, m.winner, m.tournament])}
            />
            <table className="table">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Matchup</th>
                  <th>Format</th>
                  <th>Venue</th>
                  <th>Winner</th>
                  <th>Tournament</th>
                </tr>
              </thead>
              <tbody>
                {data.map((m) => (
                  <tr key={m.id}>
                    <td>
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                        <Calendar size={14} className="muted" aria-hidden="true" />
                        {m.match_date || '–'}
                      </span>
                    </td>
                    <td>
                      <div className="player-cell">
                        <TeamBadge name={m.team1} size={24} />
                        <TeamBadge name={m.team2} size={24} />
                        <Link to={`/matches/${m.id}`} style={{ fontWeight: 600 }}>
                          {m.team1} vs {m.team2}
                        </Link>
                      </div>
                    </td>
                    <td><Badge tone="cyan">{m.match_type || '–'}</Badge></td>
                    <td className="muted">
                      {m.venue ? (
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                          <MapPin size={13} aria-hidden="true" />
                          {m.venue}
                        </span>
                      ) : '–'}
                    </td>
                    <td>
                      {m.winner ? (
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, color: 'var(--status-success)', fontWeight: 600 }}>
                          <Trophy size={13} aria-hidden="true" />
                          {m.winner}
                        </span>
                      ) : <span className="muted">No result</span>}
                    </td>
                    <td className="muted">{m.tournament || '–'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="pager">
          <button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>Previous</button>
          <span className="muted">Showing {offset + 1}–{offset + (data ? data.length : 0)}</span>
          <button disabled={!data || data.length < PAGE} onClick={() => setOffset(offset + PAGE)}>Next</button>
        </div>
      </GlassCard>
    </div>
  )
}
