import { useState } from 'react'
import { Link, NavLink, Outlet } from 'react-router-dom'
import {
  Activity,
  Award,
  BarChart3,
  Bot,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Crown,
  Film,
  GitCompare,
  Info,
  LayoutDashboard,
  Menu,
  Settings,
  Shield,
  Sparkles,
  Target,
  TrendingUp,
  Upload,
  UserCheck,
  Users,
  X,
} from 'lucide-react'
import ChatPanel from './ChatPanel.jsx'
import GlobalSearch from './GlobalSearch.jsx'
import ThemeToggle from './ThemeToggle.jsx'
import Logo from './Logo.jsx'

const NAV = [
  {
    label: 'Overview',
    items: [
      { to: '/', icon: LayoutDashboard, label: 'Dashboard' },
      { to: '/analyst', icon: Bot, label: 'AI Cricket Analyst' },
    ],
  },
  {
    label: 'Analytics',
    items: [
      { to: '/matches', icon: BarChart3, label: 'Match Analytics' },
      { to: '/predictor', icon: Target, label: 'Match Predictor' },
      { to: '/records', icon: Activity, label: 'Performance Records' },
      { to: '/compare', icon: GitCompare, label: 'Comparisons' },
    ],
  },
  {
    label: 'Players & Teams',
    items: [
      { to: '/players', icon: Users, label: 'Players' },
      { to: '/rankings', icon: TrendingUp, label: 'Rankings' },
      { to: '/roles', icon: UserCheck, label: 'Player Roles' },
      { to: '/teams', icon: Shield, label: 'Teams' },
    ],
  },
  {
    label: 'Video Intelligence',
    items: [
      { to: '/videos', icon: Film, label: 'Video Lab' },
      { to: '/upload', icon: Upload, label: 'Scorecard Import' },
      { to: '/progress', icon: CheckCircle2, label: 'Pipeline Progress' },
    ],
  },
  {
    label: 'AI & Platform',
    items: [
      { to: '/fantasy', icon: Sparkles, label: 'AI Insights' },
      { to: '/about', icon: Info, label: 'About' },
      { to: '/settings', icon: Settings, label: 'Preferences' },
      { to: '/premium', icon: Crown, label: 'Premium' },
    ],
  },
]

export default function Layout() {
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem('aicric-sidebar') === 'collapsed')
  const [mobileOpen, setMobileOpen] = useState(false)

  function toggleCollapsed() {
    const next = !collapsed
    setCollapsed(next)
    localStorage.setItem('aicric-sidebar', next ? 'collapsed' : 'expanded')
  }

  return (
    <div className={`app-shell ${collapsed ? 'app-shell--collapsed' : ''}`}>
      <aside className={`sidebar ${mobileOpen ? 'sidebar--open' : ''}`} aria-label="Sidebar">
        <div className="sidebar-brand">
          <Link to="/" className="brand" onClick={() => setMobileOpen(false)}>
            <Logo size={36} />
            <span className="brand-text">
              AiCric
            </span>
          </Link>
          <button
            className="sidebar-collapse"
            type="button"
            onClick={toggleCollapsed}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight size={16} /> : <ChevronLeft size={16} />}
          </button>
        </div>

        <nav className="sidebar-nav" aria-label="Primary navigation">
          {NAV.map((group) => (
            <div className="nav-group" key={group.label}>
              <span className="nav-group-label">{group.label}</span>
              {group.items.map(({ to, icon: Icon, label }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={to === '/'}
                  className={({ isActive }) => `nav-item ${isActive ? 'active' : ''}`}
                  data-tooltip={label}
                  title={collapsed ? label : undefined}
                  onClick={() => setMobileOpen(false)}
                >
                  <span className="nav-icon" aria-hidden="true">
                    <Icon size={18} strokeWidth={2} />
                  </span>
                  <span className="nav-label">{label}</span>
                </NavLink>
              ))}
            </div>
          ))}
        </nav>

        <Link to="/analyst" className="sidebar-footer-card" onClick={() => setMobileOpen(false)}>
          <span>AI ANALYST</span>
          <strong>Ask AiCric</strong>
          <small>Tool-grounded scouting &amp; matchups</small>
        </Link>
      </aside>

      {mobileOpen && (
        <button
          type="button"
          className="sidebar-backdrop"
          aria-label="Close navigation"
          onClick={() => setMobileOpen(false)}
        />
      )}

      <div className="app-main">
        <header className="topbar">
          <div className="topbar-inner">
            <button
              className="mobile-menu"
              type="button"
              aria-label={mobileOpen ? 'Close navigation' : 'Open navigation'}
              onClick={() => setMobileOpen((v) => !v)}
            >
              {mobileOpen ? <X size={18} /> : <Menu size={18} />}
            </button>
            <GlobalSearch />
            <div className="topbar-tools">
              <Link className="topbar-action-link" to="/videos">
                <Film size={15} aria-hidden="true" />
                <span>Video Lab</span>
              </Link>
              <Link className="topbar-action-link" to="/analyst">
                <Bot size={15} aria-hidden="true" />
                <span>Ask AiCric</span>
              </Link>
              <ThemeToggle />
            </div>
          </div>
        </header>

        <main className="container">
          <Outlet />
        </main>
      </div>

      <nav className="bottom-tabs" aria-label="Mobile navigation">
        <NavLink to="/" end><LayoutDashboard size={18} /><small>Home</small></NavLink>
        <NavLink to="/matches"><BarChart3 size={18} /><small>Matches</small></NavLink>
        <NavLink to="/analyst"><Bot size={18} /><small>Analyst</small></NavLink>
        <NavLink to="/players"><Users size={18} /><small>Players</small></NavLink>
        <NavLink to="/videos"><Film size={18} /><small>Videos</small></NavLink>
      </nav>

      <ChatPanel />
    </div>
  )
}
