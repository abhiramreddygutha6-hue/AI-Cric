import { Link } from 'react-router-dom'
import {
  Activity,
  ArrowRight,
  Award,
  BarChart3,
  Bot,
  Database,
  Film,
  Shield,
  Sparkles,
  Target,
  TrendingUp,
  Users,
} from 'lucide-react'
import { PlayerAvatar, TeamBadge } from '../components/Identity.jsx'
import ScoreRing from '../components/ScoreRing.jsx'
import StatCard from '../components/StatCard.jsx'
import { SeasonTrendChart } from '../components/charts.jsx'
import { Badge, EmptyState, ErrorState, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'
import { useApi } from '../services/useApi.js'
import { fmt } from '../services/format.js'

function StadiumHeroVisual() {
  return (
    <svg className="hero-stadium-svg" viewBox="0 0 440 320" fill="none" aria-hidden="true">
      <defs>
        <radialGradient id="pitchGlow" cx="50%" cy="62%" r="45%">
          <stop offset="0%" stopColor="#29C9D8" stopOpacity="0.34" />
          <stop offset="60%" stopColor="#5478FF" stopOpacity="0.14" />
          <stop offset="100%" stopColor="#080D19" stopOpacity="0" />
        </radialGradient>
        <linearGradient id="stadiumArc" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#5478FF" stopOpacity="0.15" />
          <stop offset="50%" stopColor="#29C9D8" stopOpacity="0.7" />
          <stop offset="100%" stopColor="#9B6CFF" stopOpacity="0.15" />
        </linearGradient>
        <linearGradient id="ballTraj" x1="0%" y1="100%" x2="100%" y2="0%">
          <stop offset="0%" stopColor="#9B6CFF" />
          <stop offset="100%" stopColor="#29C9D8" />
        </linearGradient>
      </defs>

      <ellipse cx="220" cy="210" rx="185" ry="90" fill="url(#pitchGlow)" />
      <ellipse cx="220" cy="205" rx="170" ry="74" stroke="url(#stadiumArc)" strokeWidth="1.5" strokeDasharray="6 4" />
      <ellipse cx="220" cy="205" rx="126" ry="52" stroke="rgba(170,181,200,0.22)" strokeWidth="1" />

      {/* Floodlight towers */}
      <g stroke="rgba(170,181,200,0.4)" strokeWidth="2">
        <line x1="72" y1="68" x2="88" y2="148" />
        <line x1="368" y1="68" x2="352" y2="148" />
      </g>
      <rect x="52" y="54" width="40" height="14" rx="4" fill="#151F32" stroke="#29C9D8" strokeWidth="1.4" />
      <rect x="348" y="54" width="40" height="14" rx="4" fill="#151F32" stroke="#9B6CFF" strokeWidth="1.4" />
      <circle cx="62" cy="61" r="2.2" fill="#F2F5FC" />
      <circle cx="72" cy="61" r="2.2" fill="#F2F5FC" />
      <circle cx="82" cy="61" r="2.2" fill="#29C9D8" />
      <circle cx="358" cy="61" r="2.2" fill="#F2F5FC" />
      <circle cx="368" cy="61" r="2.2" fill="#F2F5FC" />
      <circle cx="378" cy="61" r="2.2" fill="#9B6CFF" />

      {/* Pitch strip */}
      <polygon points="196,158 244,158 264,254 176,254" fill="rgba(245, 185, 76, 0.16)" stroke="rgba(245, 185, 76, 0.55)" strokeWidth="1.5" />
      <line x1="190" y1="176" x2="250" y2="176" stroke="rgba(242,245,252,0.55)" strokeWidth="1.3" />
      <line x1="181" y1="234" x2="259" y2="234" stroke="rgba(242,245,252,0.55)" strokeWidth="1.3" />

      {/* Stumps */}
      <g stroke="#F5B94C" strokeWidth="2.2" strokeLinecap="round">
        <line x1="214" y1="158" x2="214" y2="140" />
        <line x1="220" y1="158" x2="220" y2="140" />
        <line x1="226" y1="158" x2="226" y2="140" />
        <line x1="213" y1="242" x2="213" y2="222" />
        <line x1="220" y1="242" x2="220" y2="222" />
        <line x1="227" y1="242" x2="227" y2="222" />
      </g>

      {/* AI Tracking Trajectory Arc */}
      <path d="M 220 144 Q 252 178 219 218 Q 204 234 152 184" stroke="url(#ballTraj)" strokeWidth="2.6" strokeDasharray="5 4" fill="none" />
      <circle cx="219" cy="218" r="5" fill="#29C9D8" />
      <circle cx="152" cy="184" r="6" fill="#FF647C" stroke="#F2F5FC" strokeWidth="1.5" />

      {/* Telemetry HUD Pills */}
      <g>
        <rect x="268" y="102" width="126" height="42" rx="10" fill="rgba(21,31,50,0.9)" stroke="rgba(41,201,216,0.45)" />
        <text x="280" y="119" fill="#AAB5C8" fontSize="9.5" fontFamily="Inter, sans-serif" fontWeight="600">BALL TRACKING</text>
        <text x="280" y="135" fill="#29C9D8" fontSize="12" fontFamily="Manrope, sans-serif" fontWeight="800">CV PIPELINE READY</text>

        <rect x="46" y="242" width="122" height="42" rx="10" fill="rgba(21,31,50,0.9)" stroke="rgba(84,120,255,0.45)" />
        <text x="58" y="259" fill="#AAB5C8" fontSize="9.5" fontFamily="Inter, sans-serif" fontWeight="600">AI GROUNDING</text>
        <text x="58" y="275" fill="#35D39A" fontSize="12" fontFamily="Manrope, sans-serif" fontWeight="800">100% VERIFIED DB</text>
      </g>
    </svg>
  )
}

function RankingSnapshot({ kind, title, eyebrow }) {
  const { data, error, loading } = useApi(`/rankings/${kind}?limit=5`)
  const isAllRounder = kind === 'all-rounders'
  return (
    <GlassCard className="ranking-snapshot">
      <SectionHeader eyebrow={eyebrow} title={title} action="View all" to={`/rankings?kind=${kind}`} />
      {loading && <Skeleton rows={4} />}
      {error && <ErrorState title="Rankings unavailable" text={error} />}
      {data?.length === 0 && <EmptyState title="No ranking data" text="Import matches to compute rankings." />}
      {data?.map((row, index) => {
        const sub = isAllRounder
          ? `${fmt(row.batting?.runs)} runs · ${fmt(row.bowling?.wickets)} wkts`
          : kind === 'bowlers'
            ? `${row.stats?.wickets ?? 0} wkts · ${fmt(row.stats?.economy)} econ`
            : `${row.stats?.runs ?? 0} runs · ${fmt(row.stats?.strike_rate)} SR`
        return (
          <Link className="ranking-row" to={`/players/${row.player_id}`} key={row.player_id}>
            <span className="ranking-position">#{index + 1}</span>
            <PlayerAvatar name={row.name} size={36} />
            <div style={{ minWidth: 0 }}>
              <div className="ranking-name">{row.name}</div>
              <div className="ranking-meta">{sub}</div>
            </div>
            <ScoreRing score={row.score} size={38} />
          </Link>
        )
      })}
    </GlassCard>
  )
}

export default function Home() {
  const overview = useApi('/overview')
  const matches = useApi('/matches?limit=6')
  const records = useApi('/records?limit=5')

  const counts = overview.data?.counts
  const seasonTrend = overview.data?.season_trend || []
  const seasonMatchesSpark = seasonTrend.map((s) => s.matches)
  const seasonRunRateSpark = seasonTrend.map((s) => s.run_rate)
  const phases = overview.data?.phase_averages || []
  const recentVideos = overview.data?.recent_videos || []

  return (
    <div className="premium-home">
      <section className="hero-panel">
        <div className="stadium-lights" aria-hidden="true" />
        <div className="hero-copy">
          <Badge tone="cyan">AI CRICKET INTELLIGENCE COMMAND CENTRE</Badge>
          <h1>Your Ultimate Cricket <span>AI Analyst</span></h1>
          <p>
            Ball-by-ball match analytics, explainable predictions, player efficiency intelligence, and computer vision delivery tracking — grounded in real imported data.
          </p>
          <div className="hero-actions">
            <Link className="gradient-button" to="/matches">
              <BarChart3 size={17} aria-hidden="true" />
              Explore Analytics
            </Link>
            <Link className="ghost-button" to="/analyst">
              <Bot size={17} aria-hidden="true" />
              Ask AiCric
            </Link>
            <Link className="ghost-button" to="/videos">
              <Film size={17} aria-hidden="true" />
              Video Lab
            </Link>
          </div>
        </div>
        <div className="hero-visual">
          <StadiumHeroVisual />
        </div>
      </section>

      <section aria-label="Cricket overview statistics">
        {overview.error && <ErrorState title="Overview stats unavailable" text={overview.error} />}
        <div className="stats">
          <StatCard
            icon={BarChart3}
            label="Matches analysed"
            value={counts ? counts.matches.toLocaleString() : '—'}
            sub={seasonTrend.length ? `${seasonTrend[0].season}–${seasonTrend[seasonTrend.length - 1].season}` : 'Historical scorecards'}
            trend={overview.data?.tournaments?.[0]?.name || 'Cricsheet'}
            trendTone="up"
            sparkline={seasonMatchesSpark}
            to="/matches"
          />
          <StatCard
            icon={Users}
            label="Players tracked"
            value={counts ? counts.players.toLocaleString() : '—'}
            sub="Batting, bowling & role profiles"
            trend="Profiles"
            trendTone="neutral"
            to="/players"
          />
          <StatCard
            icon={Shield}
            label="Teams covered"
            value={counts ? counts.teams.toLocaleString() : '—'}
            sub="Franchise history & H2H"
            trend="Squads"
            trendTone="neutral"
            to="/teams"
          />
          <StatCard
            icon={Database}
            label="Deliveries indexed"
            value={counts ? counts.deliveries.toLocaleString() : '—'}
            sub="Ball-by-ball telemetry"
            trend="Phase splits"
            trendTone="up"
            sparkline={seasonRunRateSpark}
            to="/records"
          />
          <StatCard
            icon={Film}
            label="Videos analysed"
            value={counts ? counts.videos.toLocaleString() : '—'}
            sub={`${counts?.completed_videos ?? 0} preprocessed`}
            trend="YOLO + ByteTrack"
            trendTone="up"
            to="/videos"
          />
        </div>
      </section>

      <section className="grid-2">
        <GlassCard className="ai-insight-card">
          <div>
            <Badge tone="purple">FEATURED AI INTELLIGENCE</Badge>
            <h2>Turn 295k+ deliveries into tactical plans.</h2>
            <p className="muted" style={{ marginTop: 8 }}>
              Ask AiCric to compare player matchups, diagnose phase weaknesses, or review team chasing efficiency — every number is pulled live via database tools.
            </p>
          </div>
          {phases.length > 0 && (
            <div className="stats" style={{ marginBottom: 4 }}>
              {phases.map((p) => (
                <div key={p.phase} style={{ padding: '10px 12px', borderRadius: 10, background: 'var(--bg-secondary)', border: '1px solid var(--border-subtle)' }}>
                  <div className="section-eyebrow">{p.phase}</div>
                  <div style={{ fontWeight: 800, fontSize: '1.25rem', marginTop: 2 }}>{fmt(p.run_rate)} RPO</div>
                  <div className="muted" style={{ fontSize: '0.76rem' }}>{p.boundary_pct}% boundaries</div>
                </div>
              ))}
            </div>
          )}
          <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            <Link className="gradient-button" to="/analyst">
              Open AI Analyst <ArrowRight size={16} aria-hidden="true" />
            </Link>
            <Link className="ghost-button" to="/predictor">
              <Target size={16} aria-hidden="true" />
              Match Predictor
            </Link>
          </div>
        </GlassCard>

        <GlassCard>
          <SectionHeader
            eyebrow="PERFORMANCE GRAPH"
            title="Scoring & Match Volume by Season"
            action="Records"
            to="/records"
          />
          {overview.loading && <Skeleton rows={4} />}
          {!overview.loading && seasonTrend.length > 0 && <SeasonTrendChart data={seasonTrend} />}
          {!overview.loading && !overview.error && seasonTrend.length === 0 && (
            <EmptyState title="No seasonal trend yet" text="Import dated matches to view run-rate progression across seasons." />
          )}
        </GlassCard>
      </section>

      <section className="grid-3">
        <RankingSnapshot kind="batters" title="Top Batters" eyebrow="EFFICIENCY SCORE" />
        <RankingSnapshot kind="bowlers" title="Top Bowlers" eyebrow="EFFICIENCY SCORE" />
        <RankingSnapshot kind="all-rounders" title="Trending All-Rounders" eyebrow="DUAL IMPACT" />
      </section>

      <section className="grid-2">
        <GlassCard>
          <SectionHeader eyebrow="ALL-TIME LEADERS" title="Career Run & Wicket Milestones" action="Full Records" to="/records" />
          {records.loading && <Skeleton rows={4} />}
          {records.error && <ErrorState title="Records unavailable" text={records.error} />}
          {records.data && (
            <div className="grid-2" style={{ gap: 16 }}>
              <div>
                <h4>Top Run Scorers</h4>
                <ol className="record-list">
                  {records.data.top_run_scorers.map((r) => (
                    <li key={r.player_id}>
                      <Link to={`/players/${r.player_id}`}>{r.name}</Link>
                      <strong>{r.runs.toLocaleString()}</strong>
                    </li>
                  ))}
                </ol>
              </div>
              <div>
                <h4>Top Wicket Takers</h4>
                {records.data.top_wicket_takers?.length ? (
                  <ol className="record-list">
                    {records.data.top_wicket_takers.map((r) => (
                      <li key={r.player_id}>
                        <Link to={`/players/${r.player_id}`}>{r.name}</Link>
                        <strong>{Number.isFinite(r.wickets) ? r.wickets.toLocaleString() : '—'}</strong>
                      </li>
                    ))}
                  </ol>
                ) : (
                  <EmptyState title="No wicket data" text="Import match scorecards to calculate credited wickets." />
                )}
              </div>
            </div>
          )}
        </GlassCard>

        <GlassCard>
          <SectionHeader eyebrow="COMPUTER VISION" title="Recent Video Intelligence" action="Open Video Lab" to="/videos" />
          {overview.loading && <Skeleton rows={3} />}
          {!overview.loading && recentVideos.length === 0 && (
            <EmptyState title="No videos processed yet" text="Upload a match clip in Video Lab to run shot filtering and player tracking." to="/videos" action="Upload Video" />
          )}
          {recentVideos.length > 0 && (
            <div style={{ display: 'grid', gap: 10 }}>
              {recentVideos.map((v) => (
                <Link
                  key={v.id}
                  to={`/videos/${v.id}`}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 12,
                    padding: '10px 12px',
                    borderRadius: 10,
                    background: 'var(--bg-secondary)',
                    border: '1px solid var(--border-subtle)',
                    color: 'var(--text-primary)',
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontWeight: 600, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {v.filename || v.id}
                    </div>
                    <div className="muted" style={{ fontSize: '0.78rem' }}>
                      {v.duration_s ? `${Number(v.duration_s).toFixed(1)}s` : 'Duration —'}
                      {v.tracking_status ? ` · Tracking: ${v.tracking_status}` : ''}
                    </div>
                  </div>
                  <span className={`video-status video-status--${v.status}`}>{v.status}</span>
                </Link>
              ))}
            </div>
          )}
        </GlassCard>
      </section>

      <section>
        <SectionHeader eyebrow="RECENT RESULTS" title="Latest Analysed Matches" action="All Matches" to="/matches" />
        {matches.loading && <Skeleton rows={4} />}
        {matches.error && <ErrorState title="Matches unavailable" text={matches.error} />}
        {matches.data?.length === 0 && (
          <EmptyState title="No matches loaded" text="Upload a scorecard CSV to start analysing matches." to="/upload" action="Import Scorecard" />
        )}
        {matches.data?.length > 0 && (
          <div className="match-card-grid">
            {matches.data.map((match) => (
              <Link className="match-card" to={`/matches/${match.id}`} key={match.id}>
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, fontSize: '0.78rem' }} className="muted">
                  <span>{match.match_date || 'Date unavailable'}</span>
                  <Badge tone="cyan">{match.match_type || 'Match'}</Badge>
                </div>
                <div className="match-card-teams">
                  <div className="match-card-team-row">
                    <TeamBadge name={match.team1} size={24} />
                    <span>{match.team1}</span>
                  </div>
                  <div className="match-card-team-row">
                    <TeamBadge name={match.team2} size={24} />
                    <span>{match.team2}</span>
                  </div>
                </div>
                <div style={{ fontSize: '0.82rem', color: match.winner ? 'var(--status-success)' : 'var(--text-secondary)', fontWeight: 600 }}>
                  {match.winner ? `Winner: ${match.winner}` : (match.venue || 'Result unavailable')}
                </div>
              </Link>
            ))}
          </div>
        )}
      </section>
    </div>
  )
}
