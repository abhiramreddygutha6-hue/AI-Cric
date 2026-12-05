import { GlassCard, SectionHeader } from '../components/Premium.jsx'

export default function About() {
  return (
    <div className="premium-page">
      <SectionHeader eyebrow="AI-CRIC PLATFORM" title="About AiCric" />
      <div className="about-grid">
        <GlassCard>
          <h2>What it is</h2>
          <p>AiCric turns imported cricket match data into rankings, match analysis, player comparisons and explainable AI estimates.</p>
        </GlassCard>
        <GlassCard>
          <h2>Data sources</h2>
          <p>Cricsheet match deliveries, imported scorecards, tournament and squad records, plus optional configured live-score feeds.</p>
        </GlassCard>
        <GlassCard>
          <h2>AI approach</h2>
          <p>The assistant uses database tools before replying. Predictions use transparent historical win-rate and head-to-head features rather than invented future outcomes.</p>
        </GlassCard>
      </div>
    </div>
  )
}
