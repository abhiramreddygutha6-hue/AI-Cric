import { useEffect, useState } from 'react'
import { Badge, GlassCard } from '../components/Premium.jsx'

const KEY = 'aicric-analyst-history'
const STARTERS = [
  'Which bowlers have the strongest recent form?',
  'Compare two players',
  'Which team has the best batting record?',
  'Generate a historical match report',
]

export default function Analyst() {
  const [messages, setMessages] = useState(() => {
    try {
      return JSON.parse(localStorage.getItem(KEY)) || []
    } catch {
      return []
    }
  })
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    localStorage.setItem(KEY, JSON.stringify(messages))
  }, [messages])

  async function send(text = input) {
    const content = text.trim()
    if (!content || busy) return
    setInput('')
    const next = [...messages, { role: 'user', content }]
    setMessages([...next, { role: 'assistant', content: 'Analyzing imported cricket data…' }])
    setBusy(true)
    try {
      const response = await fetch('/api/assistant', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ messages: next }),
      })
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail || 'The AI analyst is unavailable.')
      setMessages([...next, { role: 'assistant', content: body.reply, mode: body.mode }])
    } catch (error) {
      setMessages([...next, { role: 'assistant', content: `AI analyst: ${error.message}` }])
    } finally {
      setBusy(false)
    }
  }

  function clearHistory() {
    setMessages([])
    localStorage.removeItem(KEY)
  }

  return (
    <div className="analyst-layout">
      <aside className="analyst-sidebar">
        <Badge tone="purple">AI CRICKET ANALYST</Badge>
        <h1>Ask AiCric</h1>
        <p className="muted">Answers are grounded in imported match data and may be wrong.</p>
        <button type="button" className="gradient-button" onClick={() => send('Generate a summary of the available cricket data.')}>New analysis</button>
        <button type="button" className="ghost-button" onClick={clearHistory}>Clear history</button>
      </aside>
      <GlassCard className="analyst-chat">
        <div className="analyst-messages">
          {messages.length === 0 && (
            <div className="analyst-empty">
              <span className="ai-orb" aria-hidden="true">AI</span>
              <h2>What would you like to analyse?</h2>
              <div className="starter-grid">
                {STARTERS.map((starter) => (
                  <button type="button" key={starter} onClick={() => send(starter)}>{starter}</button>
                ))}
              </div>
            </div>
          )}
          {messages.map((message, index) => (
            <div className={`analyst-message analyst-message--${message.role}`} key={`${message.role}-${index}`}>
              <strong>{message.role === 'user' ? 'You' : 'AiCric'}</strong>
              <p>{message.content}</p>
            </div>
          ))}
        </div>
        <form className="analyst-form" onSubmit={(event) => { event.preventDefault(); send() }}>
          <input
            value={input}
            onChange={(event) => setInput(event.target.value)}
            maxLength={4000}
            placeholder="Ask about players, teams, matchups or records…"
            aria-label="Message AiCric"
          />
          <button className="gradient-button" type="submit" disabled={busy}>Send</button>
        </form>
      </GlassCard>
    </div>
  )
}
