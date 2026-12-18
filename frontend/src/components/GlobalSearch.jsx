import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Calendar, Search, Trophy } from 'lucide-react'
import { PlayerAvatar, TeamBadge } from './Identity.jsx'
import { qs } from '../services/api.js'
import { useApi } from '../services/useApi.js'

export default function GlobalSearch() {
  const [text, setText] = useState('')
  const [q, setQ] = useState('')
  const [open, setOpen] = useState(false)
  const [activeIdx, setActiveIdx] = useState(0)
  const inputRef = useRef(null)
  const navigate = useNavigate()

  useEffect(() => {
    const t = setTimeout(() => setQ(text.trim()), 220)
    return () => clearTimeout(t)
  }, [text])

  useEffect(() => {
    const onShortcut = (e) => {
      if ((e.key === '/' || (e.key.toLowerCase() === 'k' && (e.metaKey || e.ctrlKey))) &&
          document.activeElement?.tagName !== 'INPUT' &&
          document.activeElement?.tagName !== 'TEXTAREA') {
        e.preventDefault()
        inputRef.current?.focus()
        setOpen(true)
      }
    }
    window.addEventListener('keydown', onShortcut)
    return () => window.removeEventListener('keydown', onShortcut)
  }, [])

  const active = q.length >= 2
  const teams = useApi(active ? `/teams${qs({ search: q, limit: 4 })}` : null)
  const players = useApi(active ? `/players${qs({ search: q, limit: 5 })}` : null)
  const matches = useApi(active ? `/matches${qs({ team: q, limit: 4 })}` : null)
  const filters = useApi(active ? '/matches/filters' : null)

  const tournamentHits = (filters.data?.tournaments || [])
    .filter((t) => t.toLowerCase().includes(q.toLowerCase()))
    .slice(0, 3)

  const groups = [
    {
      title: 'Players',
      items: (players.data || []).map((p) => ({
        key: `p${p.id}`,
        label: p.name,
        kind: 'Player',
        to: `/players/${p.id}`,
      })),
    },
    {
      title: 'Teams',
      items: (teams.data || []).map((t) => ({
        key: `t${t.id}`,
        label: t.name,
        kind: 'Team',
        to: `/teams/${t.id}`,
      })),
    },
    {
      title: 'Matches',
      items: (matches.data || []).map((m) => ({
        key: `m${m.id}`,
        label: `${m.team1} vs ${m.team2}`,
        sub: m.match_date || m.tournament || 'Match',
        kind: 'Match',
        to: `/matches/${m.id}`,
      })),
    },
    {
      title: 'Tournaments',
      items: tournamentHits.map((t) => ({
        key: `tr-${t}`,
        label: t,
        kind: 'Tournament',
        to: `/matches?tournament=${encodeURIComponent(t)}`,
      })),
    },
  ].filter((g) => g.items.length > 0)

  const flat = groups.flatMap((g) => g.items)
  const loading = teams.loading || players.loading || matches.loading

  useEffect(() => {
    setActiveIdx(0)
  }, [q])

  function go(item) {
    if (!item) return
    navigate(item.to)
    setOpen(false)
    setText('')
  }

  return (
    <div
      className="gsearch"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false)
      }}
    >
      <div className="gsearch-input-wrap">
        <Search className="gsearch-icon" size={16} aria-hidden="true" />
        <input
          ref={inputRef}
          value={text}
          placeholder="Search players, teams, matches, tournaments…"
          aria-label="Search players, teams, matches, and tournaments"
          aria-expanded={open && active}
          onChange={(e) => { setText(e.target.value); setOpen(true) }}
          onFocus={() => setOpen(true)}
          onKeyDown={(e) => {
            if (e.key === 'ArrowDown') {
              e.preventDefault()
              setActiveIdx((i) => (flat.length ? (i + 1) % flat.length : 0))
            } else if (e.key === 'ArrowUp') {
              e.preventDefault()
              setActiveIdx((i) => (flat.length ? (i - 1 + flat.length) % flat.length : 0))
            } else if (e.key === 'Enter' && flat[activeIdx]) {
              e.preventDefault()
              go(flat[activeIdx])
            } else if (e.key === 'Escape') {
              setOpen(false)
            }
          }}
        />
        <span className="gsearch-kbd" aria-hidden="true">/</span>
      </div>

      {open && active && (
        <ul className="gsearch-list" role="listbox">
          {loading && flat.length === 0 && <li className="gsearch-empty">Searching AiCric database…</li>}
          {!loading && flat.length === 0 && <li className="gsearch-empty">No matching players, teams, or matches</li>}
          {groups.map((group) => (
            <li key={group.title} role="presentation">
              <div className="gsearch-cat">{group.title}</div>
              {group.items.map((item) => {
                const idx = flat.findIndex((f) => f.key === item.key)
                return (
                  <button
                    key={item.key}
                    type="button"
                    role="option"
                    aria-selected={idx === activeIdx}
                    className={idx === activeIdx ? 'is-active' : ''}
                    onMouseEnter={() => setActiveIdx(idx)}
                    onClick={() => go(item)}
                  >
                    {item.kind === 'Team' && <TeamBadge name={item.label} size={22} />}
                    {item.kind === 'Player' && <PlayerAvatar name={item.label} size={22} />}
                    {item.kind === 'Match' && <Calendar size={16} color="var(--brand-cyan)" />}
                    {item.kind === 'Tournament' && <Trophy size={16} color="var(--status-warning)" />}
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{item.label}</span>
                    <small>{item.sub || item.kind}</small>
                  </button>
                )
              })}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
