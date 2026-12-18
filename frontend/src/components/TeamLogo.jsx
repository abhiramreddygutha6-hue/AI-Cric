import { useState } from 'react'
import { colorFor, initials } from '../services/identity.js'
import { textOn } from '../services/teams.js'
import { getTeamLogo } from '../data/teamLogos.js'

function LogoMark({ logo, name, size }) {
  const [failed, setFailed] = useState(false)
  const label = logo?.canonicalName || name || 'Unknown team'
  const background = logo?.c1 || colorFor(label)
  const code = logo?.code || initials(label, 3)

  return (
    <span
      className="team-logo"
      style={{ width: size, height: size, fontSize: Math.max(10, size * 0.32) }}
      role="img"
      aria-label={`${label} logo`}
    >
      {logo && !failed ? (
        <img src={logo.logoPath} alt="" onError={() => setFailed(true)} />
      ) : (
        <span className="team-logo-fallback" style={{ background, color: textOn(background) }}>
          {code}
        </span>
      )}
    </span>
  )
}

export default function TeamLogo({ teamId, name, size = 32 }) {
  const logo = getTeamLogo(teamId, name)
  return <LogoMark key={logo?.id || name || 'unknown'} logo={logo} name={name} size={size} />
}
