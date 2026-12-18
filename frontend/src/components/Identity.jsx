import { useState } from 'react'
import { colorFor, initials, slug } from '../services/identity.js'
import { usePhotos } from '../services/directory.js'
import TeamLogo from './TeamLogo.jsx'

// Tries each image in turn (your own file first, then a Wikimedia photo). If none loads, nothing is drawn on top.
function PhotoLayer({ sources, onOk }) {
  const [i, setI] = useState(0)
  if (i >= sources.length) return null
  return <img key={sources[i]} src={sources[i]} alt="" onLoad={() => onOk(true)} onError={() => setI(i + 1)} />
}

export const TeamBadge = ({ name, size = 32 }) => <TeamLogo name={name} size={size} />

// Player picture: a photo if one is available, otherwise coloured initials.
// Add your own at public/players/<name>.png (for example v-kohli.png); it is used before any downloaded photo.
export function PlayerAvatar({ name, size = 40 }) {
  const photos = usePhotos()
  const [ok, setOk] = useState(false)
  const sources = [`/players/${slug(name)}.png`, photos[name] && photos[name].url].filter(Boolean)
  return (
    <span className="mark round" style={{ width: size, height: size, background: colorFor(name), fontSize: size * 0.38 }} aria-hidden="true">
      {!ok && initials(name, 2)}
      <PhotoLayer sources={sources} onOk={() => setOk(true)} />
    </span>
  )
}

export function RoleBadge({ role }) {
  if (!role) return null
  const cls = role.type === 'all-rounder' ? 'allr' : role.type
  return <span className={`role role-${cls}`}>{role.label}</span>
}
