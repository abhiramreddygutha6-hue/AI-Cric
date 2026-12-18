import { useState } from 'react'
import { Link } from 'react-router-dom'
import { PlayerAvatar } from './Identity.jsx'
import Overseas from './Overseas.jsx'
import Status from './Status.jsx'
import { qs } from '../services/api.js'
import { useApi } from '../services/useApi.js'
import { fmt, yearRanges } from '../services/format.js'

export default function Squad({ teamId, season }) {
  const { data, error, loading } = useApi(`/teams/${teamId}/squad${qs({ season })}`)
  const [onlyOverseas, setOnlyOverseas] = useState(false)
  const players = data ? data.players : []
  const isSquad = !!data && data.source === 'squad'
  const shown = onlyOverseas ? players.filter((p) => p.overseas) : players
  const inSquad = players.filter((p) => p.in_squad)
  const overseasCount = (isSquad ? inSquad : players).filter((p) => p.overseas).length
  const neverPlayed = inSquad.filter((p) => p.matches === 0).length

  return (
    <section className="card">
      <h3>{isSquad ? `Squad for ${season}` : `Players who played for this team${season ? ` in ${season}` : ''}`}</h3>
      <Status loading={loading} error={error} />
      {data && players.length === 0 && <p className="muted">No players found.</p>}
      {data && players.length > 0 && (
        <>
          <p className="muted">
            {isSquad
              ? `${inSquad.length} players in the published squad, ${overseasCount} overseas, ${neverPlayed} did not play a match.`
              : `${players.length} players, ${overseasCount} marked overseas.`}{' '}
            {data.squad_seasons.length > 0 ? `Published squads are loaded for ${yearRanges(data.squad_seasons)}. ` : 'No published squads are loaded yet. '}
            {!isSquad && season && !data.squad_seasons.includes(Number(season)) && `No squad is loaded for ${season}, so this shows who played. `}
            {!isSquad && !season && 'Pick a season to see its published squad. '}
            {!data.uses_lineups && 'Run the import with --backfill-lineups to include every player in each playing XI.'}
          </p>
          <div className="filters-inline">
            <label className="check">
              <input type="checkbox" checked={onlyOverseas} onChange={(e) => setOnlyOverseas(e.target.checked)} /> Overseas players only
            </label>
            <span className="muted"><Overseas /> overseas player</span>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Player</th><th>Role</th>
                  {isSquad && <><th>Price (crore)</th><th>Joined by</th></>}
                  <th>Matches</th>{!isSquad && <th>Seasons</th>}<th>Runs for team</th><th>Wickets for team</th>
                </tr>
              </thead>
              <tbody>
                {shown.map((p) => (
                  <tr key={p.player_id} className={p.in_squad && p.matches === 0 ? 'muted-row' : ''}>
                    <td className="player-cell">
                      <PlayerAvatar name={p.name} size={26} />
                      <Link to={`/players/${p.player_id}`}>{p.name}</Link>
                      {p.captain && <span className="tag">captain</span>}
                      <Overseas show={p.overseas === true} />
                    </td>
                    <td className="muted">{p.role || '–'}</td>
                    {isSquad && <><td>{p.price_cr != null ? fmt(p.price_cr) : '–'}</td><td className="muted">{p.acquired || '–'}</td></>}
                    <td>
                      {p.matches}
                      {p.in_squad && p.matches === 0 && <span className="tag">did not play</span>}
                      {isSquad && p.in_squad === false && <span className="tag">not in list</span>}
                    </td>
                    {!isSquad && <td>{yearRanges(p.seasons)}</td>}
                    <td>{p.runs}</td>
                    <td>{p.wickets}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  )
}
