import { useState } from 'react'
import { useApi } from '../services/useApi.js'
import { Badge, EmptyState, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'

export default function Predictor() {
  const teams = useApi('/teams?limit=300')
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

  return (
    <div className="premium-page">
      <SectionHeader eyebrow="EXPLAINABLE MODEL" title="Match Predictor" />
      {teams.loading && <Skeleton rows={3} />}
      {teams.error && <div className="error-state">{teams.error}</div>}
      {teams.data?.length >= 2 ? (
        <div className="predictor-grid">
          <GlassCard>
            <form className="form predictor-form" onSubmit={predict}>
              <label>Team 1
                <select value={team1Id} onChange={(event) => setTeam1Id(event.target.value)} required>
                  <option value="">Select team</option>
                  {teams.data.map((team) => <option value={team.id} key={team.id}>{team.name}</option>)}
                </select>
              </label>
              <label>Team 2
                <select value={team2Id} onChange={(event) => setTeam2Id(event.target.value)} required>
                  <option value="">Select team</option>
                  {teams.data.map((team) => <option value={team.id} key={team.id}>{team.name}</option>)}
                </select>
              </label>
              <label>Venue
                <input value={venue} onChange={(event) => setVenue(event.target.value)} placeholder="Optional venue" />
              </label>
              <label>Format
                <select value={matchType} onChange={(event) => setMatchType(event.target.value)}>
                  <option>T20</option>
                  <option>ODI</option>
                  <option>Test</option>
                </select>
              </label>
              <button className="gradient-button" type="submit" disabled={busy}>
                {busy ? 'Calculating…' : 'Generate AI prediction'}
              </button>
            </form>
          </GlassCard>
          <GlassCard className="prediction-result">
            {error && <div className="error-state">{error}</div>}
            {!result && !error && (
              <EmptyState title="Ready to analyse" text="Choose two teams to generate a labelled historical-data estimate." />
            )}
            {result && (
              <>
                <Badge tone="purple">{result.badge}</Badge>
                <div className="winprobability">
                  <div><strong>{result.team1}</strong><b>{result.team1_win_probability}%</b></div>
                  <div className="probability-bar"><span style={{ width: `${result.team1_win_probability}%` }} /></div>
                  <div><strong>{result.team2}</strong><b>{result.team2_win_probability}%</b></div>
                </div>
                <dl className="prediction-details">
                  <div><dt>Head-to-head matches</dt><dd>{result.historical_matches}</dd></div>
                  <div><dt>Venue</dt><dd>{result.venue}</dd></div>
                  <div><dt>Format</dt><dd>{result.match_type}</dd></div>
                  <div><dt>Model</dt><dd>{result.model}</dd></div>
                </dl>
                <p className="muted">{result.caveat}</p>
              </>
            )}
          </GlassCard>
        </div>
      ) : teams.data?.length === 1 ? (
        <EmptyState title="Not enough teams" text="Import matches with at least two teams to use the predictor." />
      ) : null}
    </div>
  )
}
