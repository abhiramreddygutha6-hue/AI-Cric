import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useApi } from '../services/useApi.js'

const STATUS_LABEL = {
  done: 'Done',
  partial: 'Partial',
  missing: 'Missing',
}

export default function ProjectProgress() {
  const [refresh, setRefresh] = useState(0)
  const { data, error, loading } = useApi(`/progress?refresh=${refresh}`)

  return (
    <div className="project-progress">
      <div className="progress-heading">
        <div>
          <h1>Project Progress</h1>
          <p className="muted">Week 7–8 status is checked from the backend and stored video data. Weeks 1–6 are editable in <code>progress.json</code>.</p>
        </div>
        <button onClick={() => setRefresh((value) => value + 1)} disabled={loading}>
          {loading ? 'Checking…' : 'Refresh checks'}
        </button>
      </div>

      {loading && <p className="muted" role="status">Checking project deliverables…</p>}
      {error && <p className="error" role="alert">Could not load project progress: {error}</p>}

      {data && (
        <>
          <p className="muted">Last checked: {new Date(data.checked_at).toLocaleString()}</p>
          <div className="progress-weeks">
            {data.weeks.map((week) => (
              <article className="progress-week" key={week.week}>
                <div className="progress-week-top">
                  <span className="progress-week-number">Week {week.week}</span>
                  <span className={`video-status video-status--${week.status}`}>
                    {STATUS_LABEL[week.status] || week.status}
                  </span>
                </div>
                <h2>{week.deliverable}</h2>
                <Link to={week.href || '/'}>Open related page →</Link>
                {week.message && <p className="muted">{week.message}</p>}
                {week.week === 7 && (
                  <p className="progress-checks">
                    Completed videos with extracted frames: {week.checks.completed_videos_with_frames};
                    videos with shot metadata: {week.checks.videos_with_shot_metadata}.
                  </p>
                )}
                {week.week === 8 && (
                  <>
                    <p className="progress-checks">
                      YOLO detection: {week.checks.yolo_detection ? 'complete' : 'missing'} ·
                      ByteTrack: {week.checks.bytetrack ? 'complete' : 'missing'} ·
                      Roles: {week.checks.roles ? 'complete' : 'missing'} ·
                      Overlay: {week.checks.overlay ? 'complete' : 'missing'}.
                    </p>
                    <p className="progress-checks">
                      Distinct heuristic passes: {week.checks.passing_distinct_clip_count} ·
                      manually verified real clips: {week.checks.verified_real_clip_count}/{week.checks.required_real_clip_count}.
                      {week.checks.need_real_clips > 0 && ` Need ${week.checks.need_real_clips} more real clips.`}
                    </p>
                    {week.checks.passing_clips.length > 0 && (
                      <ul className="progress-clip-list">
                        {week.checks.passing_clips.map((clip) => (
                          <li key={clip.sha256}>
                            {clip.filename}: {clip.main_camera_percent}% main-camera
                            {clip.verified_real ? ' · verified real' : ' · not yet marked as real'}
                          </li>
                        ))}
                      </ul>
                    )}
                  </>
                )}
              </article>
            ))}
          </div>
        </>
      )}
    </div>
  )
}
