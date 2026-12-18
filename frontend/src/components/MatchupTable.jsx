import { Link } from 'react-router-dom'
import { PlayerAvatar } from './Identity.jsx'
import { GlassCard, SectionHeader } from './Premium.jsx'
import { fmt, pct } from '../services/format.js'

export default function MatchupTable({ title, opponentLabel, rows }) {
  if (!rows || !rows.length) return null
  return (
    <GlassCard>
      <SectionHeader eyebrow="HEAD-TO-HEAD" title={title} />
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>{opponentLabel}</th><th>Balls</th><th>Runs</th><th>Dismissals</th>
              <th>Strike rate</th><th>Dot %</th><th>Boundary %</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.opponent_id}>
                <td className="player-cell">
                  <PlayerAvatar name={r.opponent_name} size={24} />
                  <Link to={`/players/${r.opponent_id}`}>{r.opponent_name}</Link>
                </td>
                <td>{r.balls}</td>
                <td>{r.runs}</td>
                <td>{r.dismissals}</td>
                <td>{fmt(r.strike_rate)}</td>
                <td>{pct(r.dot_ball_pct)}</td>
                <td>{pct(r.boundary_pct)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </GlassCard>
  )
}
