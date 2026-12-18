import { Link } from 'react-router-dom'
import Term from './Term.jsx'

function Sparkline({ data }) {
  if (!Array.isArray(data) || data.length < 2) return null
  const nums = data.map((v) => Number(v) || 0)
  const min = Math.min(...nums)
  const max = Math.max(...nums)
  const span = max - min || 1
  const points = nums
    .map((v, idx) => {
      const x = (idx / (nums.length - 1)) * 100
      const y = 26 - ((v - min) / span) * 22
      return `${x.toFixed(1)},${y.toFixed(1)}`
    })
    .join(' ')

  return (
    <svg className="stat-sparkline" viewBox="0 0 100 28" preserveAspectRatio="none" aria-hidden="true">
      <polyline
        fill="none"
        stroke="var(--brand-cyan)"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        points={points}
      />
    </svg>
  )
}

export default function StatCard({ label, value, sub, trend, trendTone = 'neutral', icon: Icon, sparkline, to }) {
  const inner = (
    <>
      <div className="stat-top">
        {Icon && (
          <span className="premium-stat-icon" aria-hidden="true">
            <Icon size={17} />
          </span>
        )}
        {trend && <span className={`stat-trend stat-trend--${trendTone}`}>{trend}</span>}
      </div>
      <div>
        <div className="stat-value">{value}</div>
        <div className="stat-label"><Term label={label} /></div>
        {sub && <div className="stat-sub">{sub}</div>}
      </div>
      {sparkline && <Sparkline data={sparkline} />}
    </>
  )

  if (to) {
    return (
      <Link to={to} className="stat premium-stat-card premium-stat-card--link">
        {inner}
      </Link>
    )
  }

  return <div className="stat premium-stat-card">{inner}</div>
}
