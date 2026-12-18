import { Link } from 'react-router-dom'
import { AlertCircle, X } from 'lucide-react'

export function GlassCard({ className = '', children, ...props }) {
  return <section className={`glass-card ${className}`.trim()} {...props}>{children}</section>
}

export function Badge({ tone = 'cyan', children }) {
  return <span className={`premium-badge premium-badge--${tone}`}>{children}</span>
}

export function SectionHeader({ eyebrow, title, action, to }) {
  return (
    <header className="section-header">
      <div>
        {eyebrow && <span className="section-eyebrow">{eyebrow}</span>}
        <h2>{title}</h2>
      </div>
      {action && (to ? <Link className="gradient-button gradient-button--small" to={to}>{action}</Link> : action)}
    </header>
  )
}

export function EmptyState({ title = 'Nothing to show yet', text, action, to }) {
  return (
    <div className="empty-state" role="status">
      <div className="empty-state-orbit" aria-hidden="true" />
      <h3>{title}</h3>
      {text && <p>{text}</p>}
      {action && to && <Link className="gradient-button" to={to}>{action}</Link>}
    </div>
  )
}

export function ErrorState({ title = 'We could not load this data', text, onRetry }) {
  return (
    <div className="error-state" role="alert">
      <AlertCircle size={22} style={{ marginBottom: 6 }} aria-hidden="true" />
      <div><strong>{title}</strong></div>
      {text && <p style={{ margin: '6px 0 0' }}>{text}</p>}
      {onRetry && (
        <button type="button" className="ghost-button" style={{ marginTop: 12 }} onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  )
}

export function Skeleton({ rows = 3 }) {
  return (
    <div className="premium-skeleton" aria-label="Loading" role="status">
      {Array.from({ length: rows }, (_, index) => <span key={index} />)}
    </div>
  )
}

export function Modal({ open, title, children, onClose }) {
  if (!open) return null
  return (
    <div
      className="modal-backdrop"
      role="presentation"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <section className="modal" role="dialog" aria-modal="true" aria-label={title}>
        <header className="modal-header">
          <h2>{title}</h2>
          <button type="button" aria-label="Close" onClick={onClose}><X size={16} /></button>
        </header>
        {children}
      </section>
    </div>
  )
}
