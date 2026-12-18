import { useState } from 'react'
import { Link } from 'react-router-dom'
import { UploadCloud } from 'lucide-react'
import { GlassCard, SectionHeader } from '../components/Premium.jsx'
import { api } from '../services/api.js'

const EMPTY = { team1: '', team2: '', match_date: '', match_type: 'T20', venue: '', tournament: '', winner: '' }

export default function Upload() {
  const [form, setForm] = useState(EMPTY)
  const [file, setFile] = useState(null)
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState(null)

  const set = (key) => (e) => setForm({ ...form, [key]: e.target.value })

  async function submit(e) {
    e.preventDefault()
    setResult(null)
    setError(null)
    if (!file) {
      setError('Choose a CSV file first.')
      return
    }
    const fd = new FormData()
    fd.append('file', file)
    Object.entries(form).forEach(([k, v]) => {
      if (v.trim() !== '') fd.append(k, v.trim())
    })
    setBusy(true)
    try {
      setResult(await api.upload('/import/scorecard', fd))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="premium-page">
      <SectionHeader eyebrow="DATA INGESTION" title="Import Scorecard CSV" />
      <p className="lede">
        Upload one CSV per match, one row per delivery. Required columns: <code>innings</code>, <code>batting_team</code>, <code>over</code> (1-based), <code>ball</code>, <code>bowler</code>, <code>batter</code>, <code>runs_batter</code>. Optional: <code>non_striker</code>, <code>runs_extras</code>, <code>extra_type</code>, <code>wicket_kind</code>, <code>player_out</code>.
      </p>

      <GlassCard>
        <form className="form" onSubmit={submit}>
          <label>Scorecard CSV file
            <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files[0] || null)} />
          </label>
          <div className="grid-2">
            <label>Team 1 *<input required value={form.team1} onChange={set('team1')} placeholder="e.g. Mumbai Indians" /></label>
            <label>Team 2 *<input required value={form.team2} onChange={set('team2')} placeholder="e.g. Chennai Super Kings" /></label>
            <label>Match date *<input required type="date" value={form.match_date} onChange={set('match_date')} /></label>
            <label>Format
              <select value={form.match_type} onChange={set('match_type')}>
                <option>T20</option><option>ODI</option><option>Test</option>
              </select>
            </label>
            <label>Venue<input value={form.venue} onChange={set('venue')} placeholder="Optional stadium" /></label>
            <label>Tournament<input value={form.tournament} onChange={set('tournament')} placeholder="Optional tournament" /></label>
            <label>Winner
              <select value={form.winner} onChange={set('winner')}>
                <option value="">Not recorded</option>
                {form.team1.trim() && <option value={form.team1}>{form.team1}</option>}
                {form.team2.trim() && <option value={form.team2}>{form.team2}</option>}
              </select>
            </label>
          </div>
          <div>
            <button type="submit" className="gradient-button" disabled={busy}>
              <UploadCloud size={16} aria-hidden="true" />
              {busy ? 'Importing…' : 'Import Scorecard'}
            </button>
          </div>
        </form>

        {error && <p className="error" style={{ marginTop: 14 }}>Error: {error}</p>}
        {result && (
          <p className="success" style={{ marginTop: 14 }}>
            Imported {result.deliveries} deliveries. <Link to={`/matches/${result.match_id}`}>Open Match Analytics →</Link>
          </p>
        )}
      </GlassCard>
    </div>
  )
}
