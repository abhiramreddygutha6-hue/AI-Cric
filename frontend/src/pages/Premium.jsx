import { useState } from 'react'
import { Badge, GlassCard, Modal, SectionHeader } from '../components/Premium.jsx'

export default function Premium() {
  const [open, setOpen] = useState(false)
  const [email, setEmail] = useState('')
  const [message, setMessage] = useState('')

  async function join(event) {
    event.preventDefault()
    setMessage('')
    try {
      const response = await fetch('/api/waitlist', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email }),
      })
      const body = await response.json()
      if (!response.ok) throw new Error(body.detail || 'Could not join.')
      setMessage(body.message)
    } catch (error) {
      setMessage(error.message)
    }
  }

  return (
    <div className="premium-page">
      <SectionHeader eyebrow="PREMIUM" title="Built for deeper cricket decisions" />
      <GlassCard className="premium-hero">
        <Badge tone="gold">COMING SOON</Badge>
        <h2>Advanced insights. Cleaner decisions.</h2>
        <p className="muted">Core AiCric features remain free. Join the launch list for advanced analytics and AI match reports.</p>
        <button className="premium-gold-button" type="button" onClick={() => setOpen(true)}>Join Premium waitlist</button>
      </GlassCard>
      <Modal open={open} title="Join Premium" onClose={() => setOpen(false)}>
        <form className="form" onSubmit={join}>
          <label>Email
            <input type="email" required value={email} onChange={(event) => setEmail(event.target.value)} />
          </label>
          <button className="premium-gold-button" type="submit">Join waitlist</button>
        </form>
        {message && <p role="status">{message}</p>}
      </Modal>
    </div>
  )
}
