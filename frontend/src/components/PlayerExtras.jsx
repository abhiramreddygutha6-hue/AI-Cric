import { ByBallChart, FormChart } from './charts.jsx'
import Heatmap from './Heatmap.jsx'
import { GlassCard, SectionHeader } from './Premium.jsx'
import { useApi } from '../services/useApi.js'
import { fmt, pct } from '../services/format.js'

const PHASES = ['powerplay', 'middle', 'death']
const BAT = [
  { label: 'Strike rate', key: 'strike_rate', fmt: (v) => fmt(v) },
  { label: 'Dot balls', key: 'dot_ball_pct', lowerBetter: true, fmt: pct },
  { label: 'Boundaries', key: 'boundary_pct', fmt: pct },
]
const BOWL = [
  { label: 'Economy', key: 'economy', lowerBetter: true, fmt: (v) => fmt(v) },
  { label: 'Dot balls', key: 'dot_ball_pct', fmt: pct },
  { label: 'Boundaries conceded', key: 'boundary_pct', lowerBetter: true, fmt: pct },
]

function cellsFor(defs, byPhase) {
  return defs.map((d) => {
    const vals = PHASES.map((p) => (byPhase[p] ? byPhase[p][d.key] : null))
    const nums = vals.filter((v) => v != null)
    const lo = Math.min(...nums)
    const hi = Math.max(...nums)
    return vals.map((v) => {
      if (v == null) return { text: '–', score: null }
      const t = hi === lo ? 0.5 : (v - lo) / (hi - lo)
      return { text: d.fmt(v), score: d.lowerBetter ? 1 - t : t }
    })
  })
}

function signed(v) {
  return v > 0 ? `+${v}` : `${v}`
}

function Context({ title, data, good }) {
  if (!data) return null
  return (
    <div style={{ padding: 14, borderRadius: 12, background: 'var(--bg-secondary)', border: '1px solid var(--border-subtle)' }}>
      <h4>{title}</h4>
      <p style={{ margin: '4px 0' }}>
        <strong>{signed(data.total)}</strong> runs {good}, compared with an average player in the same phases.
      </p>
      <p className="muted" style={{ margin: 0, fontSize: '0.84rem' }}>
        {Object.entries(data.by_phase).map(([p, v]) => `${p}: ${signed(v)}`).join(' · ')}
      </p>
    </div>
  )
}

export default function PlayerExtras({ id, hasBatting, hasBowling, bat, bowl }) {
  const form = useApi(hasBatting ? `/players/${id}/form` : null)
  const byball = useApi(hasBatting ? `/players/${id}/by-ball` : null)
  const ctx = useApi(hasBatting || hasBowling ? `/players/${id}/context` : null)
  if (!hasBatting && !hasBowling) return null

  return (
    <GlassCard>
      <SectionHeader eyebrow="CAREER PROGRESSION" title="Form &amp; Phase Context" />
      <p className="muted" style={{ marginTop: 0 }}>Career progression across all imported matches.</p>
      {hasBatting && (
        <div className="grid-2" style={{ marginBottom: 18 }}>
          {form.data && form.data.innings.length > 1 && <FormChart innings={form.data.innings} />}
          {byball.data && <ByBallChart buckets={byball.data.buckets} />}
        </div>
      )}
      <h3>Phase Efficiency Heatmap</h3>
      <p className="muted">Greener cells indicate stronger relative phase performance.</p>
      <div className="grid-2">
        {hasBatting && bat && <div><h4>Batting</h4><Heatmap rows={BAT.map((d) => d.label)} cols={PHASES} cells={cellsFor(BAT, bat.by_phase)} /></div>}
        {hasBowling && bowl && <div><h4>Bowling</h4><Heatmap rows={BOWL.map((d) => d.label)} cols={PHASES} cells={cellsFor(BOWL, bowl.by_phase)} /></div>}
      </div>
      {ctx.data && (
        <div className="grid-2" style={{ marginTop: 18 }}>
          <Context title="Batting vs League Average" data={ctx.data.batting} good="above average" />
          <Context title="Bowling vs League Average" data={ctx.data.bowling} good="saved" />
        </div>
      )}
    </GlassCard>
  )
}
