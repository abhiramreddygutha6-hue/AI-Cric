import {
  Area, AreaChart, Bar, BarChart, CartesianGrid, ComposedChart, Legend, Line, LineChart,
  PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer,
  Scatter, ScatterChart, Tooltip, XAxis, YAxis, ZAxis,
} from 'recharts'

const COLORS = ['#29C9D8', '#5478FF', '#9B6CFF', '#F5B94C']
const nameOf = (inn, i) => inn.batting_team || `Innings ${i + 1}`

const TIP_STYLE = {
  backgroundColor: 'var(--bg-card)',
  border: '1px solid var(--border-strong)',
  borderRadius: '10px',
  color: 'var(--text-primary)',
  fontSize: '12px',
}

function byOver(innings, field) {
  const rows = {}
  innings.forEach((inn, i) =>
    (inn.over_stats || []).forEach((o) => {
      rows[o.over] = rows[o.over] || { over: o.over }
      rows[o.over][`i${i}`] = o[field]
    }),
  )
  return Object.values(rows).sort((a, b) => a.over - b.over)
}

export function WormChart({ innings }) {
  return (
    <div className="chart">
      <h4>Worm: Cumulative Runs by Over</h4>
      <ResponsiveContainer width="100%" height={260}>
        <LineChart data={byOver(innings, 'cumulative')}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="over" label={{ value: 'Over', position: 'insideBottom', offset: -2 }} />
          <YAxis />
          <Tooltip contentStyle={TIP_STYLE} />
          <Legend />
          {innings.map((inn, i) => (
            <Line key={i} dataKey={`i${i}`} name={nameOf(inn, i)} stroke={COLORS[i % 4]} strokeWidth={2.5} dot={false} connectNulls />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

export function ManhattanChart({ innings }) {
  return (
    <div className="chart">
      <h4>Manhattan: Runs Scored per Over</h4>
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={byOver(innings, 'runs')}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="over" />
          <YAxis />
          <Tooltip contentStyle={TIP_STYLE} />
          <Legend />
          {innings.map((inn, i) => (
            <Bar key={i} dataKey={`i${i}`} name={nameOf(inn, i)} fill={COLORS[i % 4]} radius={[4, 4, 0, 0]} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function RunRateProgressionChart({ innings }) {
  const rows = {}
  innings.forEach((inn, i) => {
    (inn.run_rate_progression || []).forEach((o) => {
      rows[o.over] = rows[o.over] || { over: o.over }
      rows[o.over][`rr${i}`] = o.cumulative_run_rate
    })
  })
  const data = Object.values(rows).sort((a, b) => a.over - b.over)
  if (!data.length) return null
  return (
    <div className="chart">
      <h4>Cumulative Run-Rate Progression</h4>
      <ResponsiveContainer width="100%" height={250}>
        <AreaChart data={data}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="over" />
          <YAxis />
          <Tooltip contentStyle={TIP_STYLE} />
          <Legend />
          {innings.map((inn, i) => (
            <Area
              key={i}
              type="monotone"
              dataKey={`rr${i}`}
              name={`${inn.batting_team || `Innings ${i + 1}`} RR`}
              stroke={COLORS[i % 4]}
              fill={COLORS[i % 4]}
              fillOpacity={0.14}
              strokeWidth={2.2}
              connectNulls
            />
          ))}
        </AreaChart>
      </ResponsiveContainer>
    </div>
  )
}

export function RunDistributionChart({ distribution }) {
  if (!distribution) return null
  const data = [
    { label: 'Dots', count: distribution.dots || 0 },
    { label: '1s', count: distribution.ones || 0 },
    { label: '2s', count: distribution.twos || 0 },
    { label: '3s', count: distribution.threes || 0 },
    { label: '4s', count: distribution.fours || 0 },
    { label: '6s', count: distribution.sixes || 0 },
    { label: 'Extras', count: distribution.extras || 0 },
  ]
  return (
    <div className="chart">
      <h4>Scoring Shot Distribution</h4>
      <ResponsiveContainer width="100%" height={230}>
        <BarChart data={data}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="label" />
          <YAxis />
          <Tooltip contentStyle={TIP_STYLE} />
          <Bar dataKey="count" name="Deliveries" fill="#5478FF" radius={[5, 5, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function SeasonTrendChart({ data }) {
  if (!Array.isArray(data) || !data.length) return null
  return (
    <div className="chart">
      <ResponsiveContainer width="100%" height={250}>
        <ComposedChart data={data}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="season" />
          <YAxis yAxisId="left" />
          <YAxis yAxisId="right" orientation="right" />
          <Tooltip contentStyle={TIP_STYLE} />
          <Legend />
          <Bar yAxisId="left" dataKey="matches" name="Matches" fill="#5478FF" radius={[4, 4, 0, 0]} />
          <Line yAxisId="right" type="monotone" dataKey="run_rate" name="Avg Run Rate" stroke="#29C9D8" strokeWidth={2.5} dot={{ r: 3 }} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}

const PRETTY = { economy: 'Economy', strike_rate: 'Strike rate', dot_ball_pct: 'Dot balls', boundary_pct: 'Boundaries', average: 'Average' }

export function RadarProfile({ title, components, color = '#29C9D8' }) {
  const data = Object.entries(components).map(([k, v]) => ({ metric: PRETTY[k] || k, value: v }))
  return (
    <div className="chart">
      <h4>{title}</h4>
      <ResponsiveContainer width="100%" height={270}>
        <RadarChart data={data} outerRadius="68%">
          <PolarGrid stroke="var(--border-subtle)" />
          <PolarAngleAxis dataKey="metric" />
          <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
          <Radar dataKey="value" stroke={color} fill={color} fillOpacity={0.3} />
          <Tooltip contentStyle={TIP_STYLE} />
        </RadarChart>
      </ResponsiveContainer>
    </div>
  )
}

function PointTip({ active, payload, xLabel, yLabel }) {
  if (!active || !payload || !payload.length) return null
  const p = payload[0].payload
  return (
    <div className="tip">
      <strong>{p.name}</strong>
      <div>{xLabel}: {p.x}</div>
      <div>{yLabel}: {p.y}</div>
    </div>
  )
}

export function ScatterPlot({ points, xLabel, yLabel, color = '#29C9D8' }) {
  const data = points.filter((p) => p.x != null && p.y != null)
  return (
    <ResponsiveContainer width="100%" height={330}>
      <ScatterChart margin={{ top: 10, right: 20, bottom: 24, left: 10 }}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis type="number" dataKey="x" name={xLabel} domain={['auto', 'auto']} label={{ value: xLabel, position: 'bottom', offset: 4 }} />
        <YAxis type="number" dataKey="y" name={yLabel} domain={['auto', 'auto']} label={{ value: yLabel, angle: -90, position: 'insideLeft' }} />
        <ZAxis type="number" dataKey="z" range={[50, 300]} />
        <Tooltip cursor={{ strokeDasharray: '3 3' }} content={<PointTip xLabel={xLabel} yLabel={yLabel} />} />
        <Scatter data={data} fill={color} fillOpacity={0.75} />
      </ScatterChart>
    </ResponsiveContainer>
  )
}

export function FormChart({ innings }) {
  const data = innings.slice(-40).map((e, i) => ({ n: i + 1, runs: e.runs, avg: e.rolling_avg }))
  return (
    <div className="chart">
      <h4>Runs in each of the last {data.length} innings, with rolling average</h4>
      <ResponsiveContainer width="100%" height={260}>
        <ComposedChart data={data}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="n" label={{ value: 'Innings, oldest to newest', position: 'insideBottom', offset: -2 }} />
          <YAxis />
          <Tooltip contentStyle={TIP_STYLE} />
          <Legend />
          <Bar dataKey="runs" name="Runs" fill="#5478FF" radius={[4, 4, 0, 0]} />
          <Line dataKey="avg" name="Rolling average" stroke="#35D39A" strokeWidth={2.5} dot={false} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}

export function ByBallChart({ buckets }) {
  const data = buckets.filter((b) => b.balls > 0)
  return (
    <div className="chart">
      <h4>Strike rate by balls faced in the innings</h4>
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={data}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="bucket" label={{ value: 'Balls faced so far', position: 'insideBottom', offset: -2 }} />
          <YAxis />
          <Tooltip contentStyle={TIP_STYLE} />
          <Bar dataKey="strike_rate" name="Strike rate" fill="#9B6CFF" radius={[5, 5, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function PhaseCompare({ batting, bowling }) {
  const data = ['powerplay', 'middle', 'death'].map((p) => ({ phase: p, scored: batting[p], conceded: bowling[p] }))
  return (
    <div className="chart">
      <h4>Runs per over by phase</h4>
      <ResponsiveContainer width="100%" height={260}>
        <BarChart data={data}>
          <CartesianGrid strokeDasharray="3 3" />
          <XAxis dataKey="phase" />
          <YAxis />
          <Tooltip contentStyle={TIP_STYLE} />
          <Legend />
          <Bar dataKey="scored" name="Scored batting" fill="#35D39A" radius={[4, 4, 0, 0]} />
          <Bar dataKey="conceded" name="Conceded bowling" fill="#FF647C" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

export function CompareRadar({ title, players }) {
  const metrics = [...new Set(players.flatMap((p) => Object.keys(p.components)))]
  const data = metrics.map((m) => {
    const row = { metric: PRETTY[m] || m }
    players.forEach((p, i) => { row[`p${i}`] = p.components[m] })
    return row
  })
  return (
    <div className="chart">
      <h4>{title}</h4>
      <ResponsiveContainer width="100%" height={300}>
        <RadarChart data={data} outerRadius="68%">
          <PolarGrid stroke="var(--border-subtle)" />
          <PolarAngleAxis dataKey="metric" />
          <PolarRadiusAxis domain={[0, 100]} tick={false} axisLine={false} />
          {players.map((p, i) => (
            <Radar key={i} dataKey={`p${i}`} name={p.name} stroke={COLORS[i % 4]} fill={COLORS[i % 4]} fillOpacity={0.22} />
          ))}
          <Legend />
          <Tooltip contentStyle={TIP_STYLE} />
        </RadarChart>
      </ResponsiveContainer>
    </div>
  )
}
