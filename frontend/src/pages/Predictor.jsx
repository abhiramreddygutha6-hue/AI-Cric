import { useState } from 'react'
import { AlertTriangle, CheckCircle2, Info, Sparkles, Target } from 'lucide-react'
import { TeamBadge } from '../components/Identity.jsx'
import { useApi } from '../services/useApi.js'
import { Badge, EmptyState, ErrorState, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'

export default function Predictor() {
  const teams = useApi('/teams?limit=300')
  const filtersMeta = useApi('/matches/filters')
  const [team1Id, setTeam1Id] = useState('')
  const [team2Id, setTeam2Id] = useState('')
  const [venue, setVenue] = useState('')
  const [matchType, setMatchType] = useState('T20')
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function predict(event) {
    event.preventDefault()
    setBusy(true)
    setError('')
    setResult(null)
    try {
      const params = new URLSearchParams({
        team1_id: team1Id,
        team2_id: team2Id,
        match_type: matchType,
      })
      if (venue.trim()) params.set('venue', venue.trim())
      const response = await fetch(`/api/predict?${params}`)
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail || 'Prediction unavailable.')
      setResult(body)
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const team1Obj = (teams.data || []).find((t) => String(t.id) === String(team1Id))
  const team2Obj = (teams.data || []).find((t) => String(t.id) === String(team2Id))

  return (
    <div className="premium-page">
      <SectionHeader
        eyebrow="EXPLAINABLE FORECASTING"
        title="Match Predictor"
      />
      <p className="lede">
        Combines verified head-to-head history and overall team win rates from imported matches. Predictions are clearly separated from verified statistics.
      </p>

      {teams.loading && <Skeleton rows={3} />}
      {teams.error && <ErrorState title="Teams unavailable" text={teams.error} />}

      {teams.data?.length >= 2 ? (
        <div className="predictor-grid">
          <GlassCard>
            <SectionHeader eyebrow="MATCH PARAMETERS" title="Configure Matchup" />
            <form className="form predictor-form" onSubmit={predict}>
              <label>Team 1
                <select value={team1Id} onChange={(event) => setTeam1Id(event.target.value)} required>
                  <option value="">Select Team 1</option>
                  {teams.data.map((team) => <option value={team.id} key={team.id}>{team.name}</option>)}
                </select>
              </label>
              <label>Team 2
                <select value={team2Id} onChange={(event) => setTeam2Id(event.target.value)} required>
                  <option value="">Select Team 2</option>
                  {teams.data.map((team) => <option value={team.id} key={team.id}>{team.name}</option>)}
                </select>
              </label>
              <label>Venue (optional)
                <input
                  list="predictor-venues"
                  value={venue}
                  onChange={(event) => setVenue(event.target.value)}
                  placeholder="Type or choose stadium…"
                />
                <datalist id="predictor-venues">
                  {(filtersMeta.data?.venues || []).map((v) => <option key={v} value={v} />)}
                </datalist>
              </label>
              <label>Match Format
                <select value={matchType} onChange={(event) => setMatchType(event.target.value)}>
                  <option>T20</option>
                  <option>ODI</option>
                  <option>Test</option>
                </select>
              </label>

              {team1Obj && team2Obj && (
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '10px 12px', borderRadius: 10, background: 'var(--bg-secondary)', border: '1px solid var(--border-subtle)' }}>
                  <div className="player-cell"><TeamBadge name={team1Obj.name} size={28} /><span>{team1Obj.name}</span></div>
                  <span className="muted" style={{ fontSize: '0.78rem', fontWeight: 700 }}>VS</span>
                  <div className="player-cell"><span>{team2Obj.name}</span><TeamBadge name={team2Obj.name} size={28} /></div>
                </div>
              )}

              <button className="gradient-button" type="submit" disabled={busy || !team1Id || !team2Id}>
                <Target size={16} aria-hidden="true" />
                {busy ? 'Calculating…' : 'Calculate Win Probability'}
              </button>
            </form>
          </GlassCard>

          <div style={{ display: 'grid', gap: 16, alignContent: 'start' }}>
            <GlassCard>
              {error && <ErrorState title="Prediction error" text={error} />}
              {!result && !error && (
                <EmptyState
                  title="Ready to analyse matchup"
                  text="Select two teams and a venue to inspect verified head-to-head factors and model-estimated win probabilities."
                />
              )}
              {result && (
                <>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                    <Badge tone="purple"><Sparkles size={12} /> {result.badge}</Badge>
                    {result.confidence && <Badge tone="gold">Confidence: {result.confidence}</Badge>}
                  </div>

                  <div className="winprobability">
                    <div>
                      <span className="player-cell">
                        <TeamBadge name={result.team1} size={32} />
                        <strong>{result.team1}</strong>
                      </span>
                      <b style={{ fontSize: '1.35rem', color: 'var(--brand-cyan)' }}>{result.team1_win_probability}%</b>
                    </div>
                    <div className="probability-bar" role="progressbar" aria-valuenow={result.team1_win_probability} aria-valuemin={0} aria-valuemax={100}>
                      <span style={{ width: `${result.team1_win_probability}%` }} />
                    </div>
                    <div>
                      <span className="player-cell">
                        <TeamBadge name={result.team2} size={32} />
                        <strong>{result.team2}</strong>
                      </span>
                      <b style={{ fontSize: '1.35rem', color: 'var(--brand-purple)' }}>{result.team2_win_probability}%</b>
                    </div>
                  </div>

                  <dl className="prediction-details">
                    <div><dt>Head-to-head sample</dt><dd>{result.historical_matches} matches</dd></div>
                    <div><dt>Format / Venue</dt><dd>{result.match_type} · {result.venue}</dd></div>
                    <div style={{ gridColumn: '1 / -1' }}><dt>Model architecture</dt><dd>{result.model}</dd></div>
                  </dl>
                </>
              )}
            </GlassCard>

            {result && (
              <GlassCard>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 12 }}>
                  <Badge tone="green"><CheckCircle2 size={12} /> VERIFIED HISTORICAL STATS</Badge>
                </div>

                {Array.isArray(result.factors) && result.factors.length > 0 && (
                  <div className="table-wrap">
                    <table className="table">
                      <thead>
                        <tr><th>Factor</th><th>{result.team1}</th><th>{result.team2}</th><th>Basis</th></tr>
                      </thead>
                      <tbody>
                        {result.factors.map((f) => (
                          <tr key={f.label}>
                            <td><strong>{f.label}</strong></td>
                            <td>{f.team1_value}</td>
                            <td>{f.team2_value}</td>
                            <td className="muted">{f.detail}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {result.team_stats && (
                  <div className="grid-2" style={{ marginTop: 14 }}>
                    {[result.team1, result.team2].map((name) => {
                      const st = result.team_stats[name]
                      if (!st) return null
                      return (
                        <div key={name} style={{ padding: 12, borderRadius: 10, background: 'var(--bg-secondary)', border: '1px solid var(--border-subtle)' }}>
                          <div style={{ fontWeight: 700, marginBottom: 6 }}>{name} Recent Form</div>
                          <div className="form-chips">
                            {st.recent_form?.length
                              ? st.recent_form.map((r, i) => <span key={i} className={`chip chip-${r}`}>{r}</span>)
                              : <span className="muted">No recent matches</span>}
                          </div>
                        </div>
                      )
                    })}
                  </div>
                )}

                <div className="video-warning" style={{ marginTop: 14, display: 'flex', gap: 10, alignItems: 'flex-start' }}>
                  <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: 2 }} />
                  <div style={{ fontSize: '0.84rem' }}>
                    <strong>Model Limitations:</strong> {result.caveat} Toss outcomes, live squad injuries, weather, and pitch conditions are not included in this baseline model.
                  </div>
                </div>
              </GlassCard>
            )}
          </div>
        </div>
      ) : teams.data?.length === 1 ? (
        <EmptyState title="Not enough teams" text="Import matches with at least two teams to use the predictor." />
      ) : null}
    </div>
  )
}
