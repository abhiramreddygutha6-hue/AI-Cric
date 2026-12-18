import { useEffect, useState } from 'react'
import { Monitor, Moon, Sun } from 'lucide-react'

const KEY = 'aicric-theme'
const NEXT = { system: 'light', light: 'dark', dark: 'system' }
const ICON = { system: Monitor, light: Sun, dark: Moon }

function read() {
  try {
    return localStorage.getItem(KEY) || 'system'
  } catch {
    return 'system'
  }
}

export default function ThemeToggle() {
  const [mode, setMode] = useState(read)

  useEffect(() => {
    const el = document.documentElement
    if (mode === 'system') el.removeAttribute('data-theme')
    else el.setAttribute('data-theme', mode)
    try {
      localStorage.setItem(KEY, mode)
    } catch {
      /* storage unavailable */
    }
    window.dispatchEvent(new CustomEvent('aicric-theme-change', { detail: mode }))
  }, [mode])

  useEffect(() => {
    const onSync = (e) => {
      if (e.detail && e.detail !== mode) setMode(e.detail)
    }
    window.addEventListener('aicric-theme-change', onSync)
    return () => window.removeEventListener('aicric-theme-change', onSync)
  }, [mode])

  const Icon = ICON[mode] || Monitor

  return (
    <button
      type="button"
      className="theme-btn"
      onClick={() => setMode(NEXT[mode])}
      title={`Theme: ${mode}. Click to switch to ${NEXT[mode]}.`}
      aria-label={`Theme: ${mode}. Switch to ${NEXT[mode]}.`}
    >
      <Icon size={15} aria-hidden="true" />
      <span>{mode.charAt(0).toUpperCase() + mode.slice(1)}</span>
    </button>
  )
}
