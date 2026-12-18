import { useEffect, useState } from 'react'
import { CheckCircle2, Monitor, Moon, Sun, Wrench } from 'lucide-react'
import { Badge, GlassCard, SectionHeader } from '../components/Premium.jsx'
import { useApi } from '../services/useApi.js'

const THEME_KEY = 'aicric-theme'

export default function Settings() {
  const health = useApi('/health')
  const overview = useApi('/overview')
  const [theme, setTheme] = useState(() => {
    try {
      return localStorage.getItem(THEME_KEY) || 'system'
    } catch {
      return 'system'
    }
  })

  useEffect(() => {
    const el = document.documentElement
    if (theme === 'system') el.removeAttribute('data-theme')
    else el.setAttribute('data-theme', theme)
    try {
      localStorage.setItem(THEME_KEY, theme)
    } catch {
      /* ignore */
    }
    window.dispatchEvent(new CustomEvent('aicric-theme-change', { detail: theme }))
  }, [theme])

  return (
    <div className="premium-page">
      <SectionHeader eyebrow="SYSTEM & APPEARANCE" title="Preferences &amp; Platform Status" />

      <div className="grid-2">
        <GlassCard>
          <SectionHeader eyebrow="APPEARANCE" title="Theme Selection" />
          <p className="muted" style={{ marginTop: 0 }}>
            Choose how AiCric renders across all dashboards, charts, and video workspaces.
          </p>
          <div className="tabs">
            <button type="button" className={theme === 'dark' ? 'active' : ''} onClick={() => setTheme('dark')}>
              <Moon size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> Dark
            </button>
            <button type="button" className={theme === 'light' ? 'active' : ''} onClick={() => setTheme('light')}>
              <Sun size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> Light
            </button>
            <button type="button" className={theme === 'system' ? 'active' : ''} onClick={() => setTheme('system')}>
              <Monitor size={14} style={{ marginRight: 6, verticalAlign: 'middle' }} /> System
            </button>
          </div>
        </GlassCard>

        <GlassCard>
          <SectionHeader eyebrow="BACKEND TELEMETRY" title="API &amp; Database Diagnostics" />
          <div style={{ display: 'grid', gap: 10 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span className="muted">FastAPI Backend</span>
              {health.data?.status === 'ok' ? (
                <Badge tone="green"><CheckCircle2 size={12} /> Connected</Badge>
              ) : (
                <Badge tone="red">Checking / Offline</Badge>
              )}
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span className="muted">Indexed Matches</span>
              <strong>{overview.data?.counts?.matches?.toLocaleString() ?? '—'}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span className="muted">Indexed Deliveries</span>
              <strong>{overview.data?.counts?.deliveries?.toLocaleString() ?? '—'}</strong>
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <span className="muted">Stored Video Clips</span>
              <strong>{overview.data?.counts?.videos ?? '—'}</strong>
            </div>
          </div>
        </GlassCard>
      </div>

      <GlassCard>
        <SectionHeader eyebrow="DATA INTEGRITY" title="Transparency &amp; Grounding Policy" />
        <p className="muted" style={{ margin: 0 }}>
          AiCric strictly separates verified scorecard records from model estimates and computer-vision heuristics. No statistics are fabricated; AI Analyst responses cite the database tools used to compute every number.
        </p>
      </GlassCard>
    </div>
  )
}
