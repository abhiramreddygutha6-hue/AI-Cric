import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import {
  Bot,
  Download,
  Mic,
  MicOff,
  Plus,
  Send,
  Sparkles,
  Trash2,
  User,
  Wrench,
} from 'lucide-react'
import { Badge, GlassCard } from '../components/Premium.jsx'
import { PlayerAvatar, TeamBadge } from '../components/Identity.jsx'
import { useApi } from '../services/useApi.js'
import { qs } from '../services/api.js'

const SESSIONS_KEY = 'aicric-analyst-sessions-v2'
const STARTERS = [
  'Who are the best bowlers in the death overs?',
  'Who are the top batters in the powerplay?',
  'How is V Kohli doing across phases?',
  'How has V Kohli done against JJ Bumrah?',
  'Analyse Mumbai Indians recent performance and strengths',
  'Compare JJ Bumrah and Rashid Khan bowling efficiency',
]

const FOLLOW_UPS = [
  'Break down their death-overs performance',
  'Show top bowlers in the powerplay in 2023',
  'Who are the top batters overall?',
]

function createSession(title = 'New analysis') {
  return {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
    title,
    updatedAt: new Date().toISOString(),
    messages: [],
  }
}

function loadSessions() {
  try {
    const raw = JSON.parse(localStorage.getItem(SESSIONS_KEY))
    if (Array.isArray(raw) && raw.length) return raw
  } catch {
    /* ignore corrupt storage */
  }
  return [createSession()]
}

export default function Analyst() {
  const [searchParams, setSearchParams] = useSearchParams()
  const [sessions, setSessions] = useState(loadSessions)
  const [activeId, setActiveId] = useState(() => loadSessions()[0].id)
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [listening, setListening] = useState(false)
  const [contextQuery, setContextQuery] = useState('')
  const [debouncedContext, setDebouncedContext] = useState('')
  const endRef = useRef(null)
  const recognitionRef = useRef(null)
  const autoSentRef = useRef('')

  const activeSession = sessions.find((s) => s.id === activeId) || sessions[0]
  const messages = activeSession?.messages || []

  useEffect(() => {
    localStorage.setItem(SESSIONS_KEY, JSON.stringify(sessions))
  }, [sessions])

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages.length, busy])

  useEffect(() => {
    const t = setTimeout(() => setDebouncedContext(contextQuery.trim()), 250)
    return () => clearTimeout(t)
  }, [contextQuery])

  const ctxPlayers = useApi(debouncedContext.length >= 2 ? `/players${qs({ search: debouncedContext, limit: 4 })}` : null)
  const ctxTeams = useApi(debouncedContext.length >= 2 ? `/teams${qs({ search: debouncedContext, limit: 3 })}` : null)

  async function send(text = input) {
    const content = text.trim()
    if (!content || busy) return
    setInput('')

    const targetId = activeSession.id
    const nextMessages = [...messages, { role: 'user', content, ts: new Date().toISOString() }]
    setSessions((prev) =>
      prev.map((s) =>
        s.id === targetId
          ? {
              ...s,
              title: s.messages.length === 0 ? content.slice(0, 42) : s.title,
              updatedAt: new Date().toISOString(),
              messages: nextMessages,
            }
          : s,
      ),
    )
    setBusy(true)
    try {
      const apiMessages = nextMessages.slice(-20).map(({ role, content: c }) => ({ role, content: c }))
      const response = await fetch('/api/assistant', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages: apiMessages }),
      })
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail || 'The AI analyst is unavailable.')
      setSessions((prev) =>
        prev.map((s) =>
          s.id === targetId
            ? {
                ...s,
                updatedAt: new Date().toISOString(),
                messages: [
                  ...nextMessages,
                  {
                    role: 'assistant',
                    content: body.reply,
                    mode: body.mode,
                    tools: body.tools_used || [],
                    ts: new Date().toISOString(),
                  },
                ],
              }
            : s,
        ),
      )
    } catch (error) {
      setSessions((prev) =>
        prev.map((s) =>
          s.id === targetId
            ? {
                ...s,
                messages: [
                  ...nextMessages,
                  { role: 'assistant', content: `AI analyst error: ${error.message}`, error: true },
                ],
              }
            : s,
        ),
      )
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    const q = searchParams.get('q')
    if (q && q.trim() && autoSentRef.current !== q) {
      autoSentRef.current = q
      setInput(q)
      setSearchParams({}, { replace: true })
    }
  }, [searchParams, setSearchParams])

  function startNewChat() {
    const s = createSession()
    setSessions((prev) => [s, ...prev].slice(0, 12))
    setActiveId(s.id)
  }

  function clearAll() {
    const fresh = [createSession()]
    setSessions(fresh)
    setActiveId(fresh[0].id)
  }

  function downloadReport() {
    if (!messages.length) return
    const lines = [
      `# AiCric Analyst Report`,
      `Topic: ${activeSession.title}`,
      `Exported: ${new Date().toLocaleString()}`,
      '',
      ...messages.map((m) => {
        const who = m.role === 'user' ? 'User' : 'AiCric Analyst'
        const tools = m.tools?.length ? `\n[Tools queried: ${[...new Set(m.tools)].join(', ')}]` : ''
        return `## ${who}\n${m.content}${tools}\n`
      }),
    ]
    const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `aicric-analysis-${Date.now()}.md`
    a.click()
    URL.revokeObjectURL(url)
  }

  const speechSupported = typeof window !== 'undefined' && Boolean(window.SpeechRecognition || window.webkitSpeechRecognition)

  function toggleVoice() {
    if (!speechSupported) return
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop()
      setListening(false)
      return
    }
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition
    const rec = new SpeechRec()
    rec.lang = 'en-US'
    rec.interimResults = false
    rec.onresult = (e) => {
      const transcript = e.results?.[0]?.[0]?.transcript
      if (transcript) setInput((prev) => (prev ? `${prev} ${transcript}` : transcript))
    }
    rec.onerror = () => setListening(false)
    rec.onend = () => setListening(false)
    recognitionRef.current = rec
    setListening(true)
    rec.start()
  }

  return (
    <div className="analyst-layout">
      <aside className="analyst-sidebar">
        <Badge tone="purple">AI CRICKET ANALYST</Badge>
        <h1 style={{ fontSize: '1.45rem', margin: 0 }}>Ask AiCric</h1>
        <p className="muted" style={{ fontSize: '0.84rem', margin: 0 }}>
          Responses call live database tools for player stats, matchups, team profiles, and rankings.
        </p>

        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button type="button" className="gradient-button gradient-button--small" style={{ flex: 1 }} onClick={startNewChat}>
            <Plus size={15} aria-hidden="true" /> New chat
          </button>
          <button type="button" className="ghost-button" style={{ minHeight: 34, padding: '6px 10px' }} onClick={downloadReport} disabled={!messages.length} title="Download analysis report">
            <Download size={15} aria-hidden="true" />
          </button>
          <button type="button" className="ghost-button" style={{ minHeight: 34, padding: '6px 10px' }} onClick={clearAll} title="Clear all conversations">
            <Trash2 size={15} aria-hidden="true" />
          </button>
        </div>

        <div style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: 10 }}>
          <div className="section-eyebrow" style={{ marginBottom: 6 }}>Quick Context Lookup</div>
          <input
            value={contextQuery}
            onChange={(e) => setContextQuery(e.target.value)}
            placeholder="Find player or team…"
            style={{ width: '100%', minWidth: 0, fontSize: '0.83rem', padding: '7px 10px' }}
          />
          {debouncedContext.length >= 2 && (
            <div style={{ display: 'grid', gap: 5, marginTop: 8 }}>
              {(ctxPlayers.data || []).map((p) => (
                <div key={`p-${p.id}`} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, fontSize: '0.8rem', padding: '5px 8px', borderRadius: 8, background: 'var(--bg-secondary)' }}>
                  <Link to={`/players/${p.id}`} className="player-cell" style={{ minWidth: 0, overflow: 'hidden' }}>
                    <PlayerAvatar name={p.name} size={20} />
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{p.name}</span>
                  </Link>
                  <button
                    type="button"
                    style={{ padding: '2px 7px', fontSize: '0.72rem' }}
                    onClick={() => send(`How is ${p.name} performing across phases?`)}
                  >
                    Ask
                  </button>
                </div>
              ))}
              {(ctxTeams.data || []).map((t) => (
                <div key={`t-${t.id}`} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, fontSize: '0.8rem', padding: '5px 8px', borderRadius: 8, background: 'var(--bg-secondary)' }}>
                  <Link to={`/teams/${t.id}`} className="player-cell" style={{ minWidth: 0, overflow: 'hidden' }}>
                    <TeamBadge name={t.name} size={20} />
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{t.name}</span>
                  </Link>
                  <button
                    type="button"
                    style={{ padding: '2px 7px', fontSize: '0.72rem' }}
                    onClick={() => send(`Analyse ${t.name} overall performance and phase run rates`)}
                  >
                    Ask
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div style={{ borderTop: '1px solid var(--border-subtle)', paddingTop: 10 }}>
          <div className="section-eyebrow" style={{ marginBottom: 6 }}>Conversation History</div>
          <div style={{ display: 'grid', gap: 4, maxHeight: 220, overflowY: 'auto' }}>
            {sessions.map((s) => (
              <button
                key={s.id}
                type="button"
                onClick={() => setActiveId(s.id)}
                style={{
                  textAlign: 'left',
                  padding: '7px 10px',
                  fontSize: '0.82rem',
                  borderRadius: 8,
                  background: s.id === activeSession.id ? 'rgba(84,120,255,0.18)' : 'transparent',
                  borderColor: s.id === activeSession.id ? 'rgba(84,120,255,0.4)' : 'transparent',
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  whiteSpace: 'nowrap',
                }}
              >
                {s.title}
              </button>
            ))}
          </div>
        </div>
      </aside>

      <GlassCard className="analyst-chat">
        <div className="analyst-messages">
          {messages.length === 0 && (
            <div className="analyst-empty">
              <span className="ai-orb" aria-hidden="true"><Bot size={30} /></span>
              <h2>What would you like to analyse?</h2>
              <p className="muted" style={{ margin: 0 }}>
                Ask about batter/bowler form, head-to-head records, phase efficiency, or match tactics.
              </p>
              <div className="starter-grid">
                {STARTERS.map((starter) => (
                  <button type="button" key={starter} onClick={() => send(starter)}>
                    <Sparkles size={13} style={{ marginRight: 6, color: 'var(--brand-cyan)', verticalAlign: 'middle' }} />
                    {starter}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((message, index) => (
            <div className={`analyst-message analyst-message--${message.role}`} key={`${message.role}-${index}`}>
              <div className="analyst-message-head">
                <strong style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                  {message.role === 'user' ? <User size={13} /> : <Bot size={13} />}
                  {message.role === 'user' ? 'You' : 'AiCric Intelligence'}
                </strong>
                {message.mode && (
                  <Badge tone={message.mode === 'ai' ? 'cyan' : 'purple'}>
                    {message.mode === 'ai' ? 'AI + Tools' : 'Local DB Engine'}
                  </Badge>
                )}
              </div>
              <p>{message.content}</p>
              {message.tools && message.tools.length > 0 && (
                <div className="bubble-note" style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap', marginTop: 8 }}>
                  <Wrench size={12} />
                  <span>Verified sources: {[...new Set(message.tools)].join(' · ')}</span>
                </div>
              )}
            </div>
          ))}

          {busy && (
            <div className="analyst-message analyst-message--assistant">
              <div className="analyst-message-head">
                <strong><Bot size={13} /> AiCric Intelligence</strong>
              </div>
              <p className="muted">Querying cricket database &amp; computing metrics…</p>
            </div>
          )}

          {!busy && messages.length > 0 && messages[messages.length - 1].role === 'assistant' && (
            <div className="chips" style={{ marginTop: 4 }}>
              {FOLLOW_UPS.map((f) => (
                <button key={f} type="button" className="chip-pick" onClick={() => send(f)}>
                  {f}
                </button>
              ))}
            </div>
          )}
          <div ref={endRef} />
        </div>

        <form className="analyst-form" onSubmit={(event) => { event.preventDefault(); send() }}>
          {speechSupported && (
            <button
              type="button"
              className="ghost-button"
              style={{ minHeight: 40, padding: '0 11px', borderColor: listening ? 'var(--status-error)' : undefined }}
              onClick={toggleVoice}
              title={listening ? 'Stop voice input' : 'Voice input'}
              aria-label={listening ? 'Stop voice input' : 'Voice input'}
            >
              {listening ? <MicOff size={16} color="var(--status-error)" /> : <Mic size={16} />}
            </button>
          )}
          <input
            value={input}
            onChange={(event) => setInput(event.target.value)}
            maxLength={4000}
            placeholder="Ask about players (e.g. V Kohli, JJ Bumrah), phase rankings, or matchups…"
            aria-label="Message AiCric"
          />
          <button className="gradient-button" type="submit" disabled={busy || !input.trim()}>
            <Send size={15} aria-hidden="true" />
            Send
          </button>
        </form>
      </GlassCard>
    </div>
  )
}
