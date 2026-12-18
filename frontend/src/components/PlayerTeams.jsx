import { Link } from 'react-router-dom'
import { TeamBadge } from './Identity.jsx'
import { useApi } from '../services/useApi.js'
import { yearRanges } from '../services/format.js'

export default function PlayerTeams({ id }) {
  const { data } = useApi(`/players/${id}/teams`)
  if (!data || data.teams.length === 0) return null
  return (
    <section className="card">
      <h3>Teams played for</h3>
      <div className="table-wrap">
        <table className="table">
          <thead><tr><th>Team</th><th>Matches</th><th>Seasons</th></tr></thead>
          <tbody>
            {data.teams.map((t) => (
              <tr key={t.team_id}>
                <td className="player-cell"><TeamBadge name={t.team} size={24} /><Link to={`/teams/${t.team_id}`}>{t.team}</Link></td>
                <td>{t.matches}</td>
                <td>{yearRanges(t.seasons)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
