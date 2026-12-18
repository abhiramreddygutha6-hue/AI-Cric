import { useEffect, useRef, useState } from 'react'
import { Bot, Maximize2, Send, Trash2, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { api } from '../services/api.js'

const STARTERS = [
  'Who are the best bowlers in the death overs?',
  'Compare V Kohli’s strike rate by phase.',
  'How has V Kohli done against JJ Bumrah?',
]

export default function ChatPanel() {
  const [open, setOpen] = useState(false)
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [mode, setMode] = useState(null)
  const endRef = useRef(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, busy, open])

  async function send(text) {
    const content = text.trim()
    if (!content || busy) return
    const next = [...messages, { role: 'user', content }]
    setMessages(next)
    setInput('')
    setError(null)
    setBusy(true)
    try {
      const history = next.slice(-20).map(({ role, content: c }) => ({ role, content: c }))
      const res = await api.post('/chat', { messages: history })
      setMode(res.mode)
      setMessages([...next, { role: 'assistant', content: res.reply, tools: res.tools_used }])
    } catch (e) {
      setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  if (!open) {
    return (
      <button type="button" className="chat-fab" onClick={() => setOpen(true)}>
        <Bot size={18} aria-hidden="true" />
        Ask AiCric
      </button>
    )
  }

  return (
    <aside className="chat" aria-label="AiCric assistant">
      <header className="chat-head">
        <strong style={{ display: 'inline-flex', alignItems: 'center', gap: 7 }}>
          <Bot size={17} color="var(--brand-cyan)" />
          Ask AiCric
        </strong>
        <div style={{ display: 'flex', gap: 6 }}>
          <Link
            to="/analyst"
            onClick={() => setOpen(false)}
            title="Open full AI Analyst workspace"
            style={{ display: 'inline-grid', placeItems: 'center', padding: '4px 7px', borderRadius: 7, border: '1px solid var(--border-subtle)', color: 'var(--text-secondary)' }}
          >
            <Maximize2 size={14} />
          </Link>
          {messages.length > 0 && (
            <button type="button" onClick={() => { setMessages([]); setError(null) }} title="Clear chat">
              <Trash2 size={14} />
            </button>
          )}
          <button type="button" onClick={() => setOpen(false)} aria-label="Close chat">
            <X size={15} />
          </button>
        </div>
      </header>
      {mode === 'local' && (
        <p className="chat-mode">
          Local DB mode: answers player stats, phase leaderboards, and matchups directly from imported records.
        </p>
      )}
      <div className="chat-body">
        {messages.length === 0 && (
          <div>
            <p className="muted" style={{ fontSize: '0.86rem' }}>
              Ask about players, phase rankings, or head-to-head matchups. Every figure comes from imported matches.
            </p>
            {STARTERS.map((s) => (
              <button type="button" key={s} className="chat-starter" onClick={() => send(s)}>{s}</button>
            ))}
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`bubble ${m.role}`}>
            {m.content}
            {m.tools && m.tools.length > 0 && (
              <div className="bubble-note">Verified via: {[...new Set(m.tools)].join(', ')}</div>
            )}
          </div>
        ))}
        {busy && <p className="muted" style={{ fontSize: '0.85rem' }}>Looking at the numbers…</p>}
        {error && <p className="error" style={{ fontSize: '0.85rem' }}>{error}</p>}
        <div ref={endRef} />
      </div>
      <form className="chat-form" onSubmit={(e) => { e.preventDefault(); send(input) }}>
        <input value={input} onChange={(e) => setInput(e.target.value)} placeholder="Ask a cricket question…" disabled={busy} />
        <button type="submit" className="gradient-button gradient-button--small" disabled={busy || !input.trim()}>
          <Send size={14} aria-hidden="true" />
        </button>
      </form>
    </aside>
  )
}
