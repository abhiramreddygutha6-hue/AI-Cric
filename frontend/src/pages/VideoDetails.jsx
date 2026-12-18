import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  Activity,
  ArrowLeft,
  Download,
  Eye,
  EyeOff,
  Film,
  Maximize,
  Pause,
  Play,
  RefreshCw,
  SkipBack,
  SkipForward,
  SplitSquareHorizontal,
  Trash2,
} from 'lucide-react'
import StatCard from '../components/StatCard.jsx'
import { Badge, EmptyState, ErrorState, GlassCard, SectionHeader, Skeleton } from '../components/Premium.jsx'

const VIDEO_API = '/api/videos'
const STATUS_LABEL = {
  pending: 'Pending',
  processing: 'Processing',
  completed: 'Completed',
  failed: 'Failed',
}
const REASON_LABEL = {
  crowd: 'Crowd',
  close_up: 'Close-up',
  graphic_overlay: 'Graphics/overlay',
  replay: 'Replay',
  other: 'Camera moving or no pitch detected',
  moving_camera: 'Camera moving',
  batter_view: 'Batter-side view',
  wide_field: 'Wide field without a centered pitch',
  no_pitch_detected: 'No pitch detected',
}
const LABEL_TITLE = {
  main_camera: 'Main camera',
  batter_view: 'Batter view',
  wide_field: 'Wide field',
  close_up: 'Close-up',
  crowd: 'Crowd',
  replay: 'Replay',
  graphic: 'Graphic',
  moving_camera: 'Moving camera',
  other: 'Other',
}
const MODE_DESCRIPTION = {
  strict: 'Keep only main-camera shots.',
  auto: 'Keep everything except crowd, graphics, and replays.',
  all: 'Keep every shot.',
}
const ROLE_COLOR = {
  bowler: '#29C9D8',
  batter: '#35D39A',
  wicketkeeper: '#F5B94C',
  fielder: '#5478FF',
  umpire: '#9B6CFF',
  other: '#AAB5C8',
}

function shotReasonLabel(shot) {
  return shot.reason ? REASON_LABEL[shot.reason] || shot.reason : 'Accepted'
}

function formatDuration(seconds) {
  if (seconds == null) return '—'
  return seconds >= 60
    ? `${Math.floor(seconds / 60)} min ${Math.round(seconds % 60)} sec`
    : `${Number(seconds).toFixed(1)} sec`
}

export default function VideoDetails() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [video, setVideo] = useState(null)
  const [loading, setLoading] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [trackError, setTrackError] = useState('')
  const [actionError, setActionError] = useState('')
  const [reprocessMode, setReprocessMode] = useState('auto')
  const [shotDrafts, setShotDrafts] = useState([])
  const [shotEditsDirty, setShotEditsDirty] = useState(false)
  const [busyAction, setBusyAction] = useState('')
  const [deleteBusy, setDeleteBusy] = useState(false)
  const [frameLabelFilter, setFrameLabelFilter] = useState('all')

  // Pro Video Workspace state
  const [tracksPayload, setTracksPayload] = useState(null)
  const [viewMode, setViewMode] = useState('annotated') // annotated | original | split
  const [showOverlay, setShowOverlay] = useState(true)
  const [isPlaying, setIsPlaying] = useState(false)
  const [playbackRate, setPlaybackRate] = useState(1)
  const [currentTime, setCurrentTime] = useState(0)
  const [playerDuration, setPlayerDuration] = useState(0)

  const primaryVideoRef = useRef(null)
  const secondaryVideoRef = useRef(null)
  const canvasRef = useRef(null)
  const playerShellRef = useRef(null)

  const loadVideo = useCallback(async () => {
    try {
      const response = await fetch(`${VIDEO_API}/${encodeURIComponent(id)}`)
      if (!response.ok) throw new Error(`Server returned ${response.status}`)
      const body = await response.json()
      setVideo(body)
      setLoadError('')
    } catch (error) {
      setLoadError(`Could not load video details: ${error.message}`)
    } finally {
      setLoading(false)
    }
  }, [id])

  useEffect(() => {
    setLoading(true)
    loadVideo()
  }, [loadVideo])

  useEffect(() => {
    if (video?.mode) setReprocessMode(video.mode)
  }, [video?.mode])

  useEffect(() => {
    if (video && !video.annotated_video_url && viewMode !== 'original') {
      setViewMode('original')
    } else if (video?.annotated_video_url && viewMode === 'original' && tracksPayload == null) {
      setViewMode('annotated')
    }
  }, [video?.annotated_video_url]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!video?.tracks_url) {
      setTracksPayload(null)
      return
    }
    let cancelled = false
    fetch(video.tracks_url)
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!cancelled && data) setTracksPayload(data)
      })
      .catch(() => {})
    return () => { cancelled = true }
  }, [video?.tracks_url])

  useEffect(() => {
    if (!video || shotEditsDirty) return
    setShotDrafts((video.shots || []).map((shot) => ({
      label: shot.label,
      keep: shot.keep !== false,
    })))
  }, [video, shotEditsDirty])

  useEffect(() => {
    const trackingBusy = ['pending', 'processing'].includes(video?.tracking?.status)
    if (!video || (!['pending', 'processing'].includes(video.status) && !trackingBusy)) return undefined
    const timer = window.setInterval(loadVideo, 2000)
    return () => window.clearInterval(timer)
  }, [video, loadVideo])

  const fps = Number(tracksPayload?.fps || video?.fps || 25)
  const currentFrameIndex = Math.max(0, Math.round(currentTime * fps))

  const frameMap = useMemo(() => {
    const map = new Map()
    ;(tracksPayload?.frames || []).forEach((rec) => {
      map.set(Number(rec.frame_index), rec.players || [])
    })
    return map
  }, [tracksPayload])

  const ballMap = useMemo(() => {
    const map = new Map()
    ;(tracksPayload?.ball_observations || []).forEach((b) => {
      const list = map.get(Number(b.frame_index)) || []
      list.push(b)
      map.set(Number(b.frame_index), list)
    })
    return map
  }, [tracksPayload])

  // Find closest tracked frame (within ±2 frames for smooth display)
  const activeFramePlayers = useMemo(() => {
    for (let d = 0; d <= 2; d += 1) {
      if (frameMap.has(currentFrameIndex + d)) return frameMap.get(currentFrameIndex + d)
      if (d > 0 && frameMap.has(currentFrameIndex - d)) return frameMap.get(currentFrameIndex - d)
    }
    return []
  }, [frameMap, currentFrameIndex])

  const activeFrameBalls = useMemo(() => {
    for (let d = 0; d <= 2; d += 1) {
      if (ballMap.has(currentFrameIndex + d)) return ballMap.get(currentFrameIndex + d)
    }
    return []
  }, [ballMap, currentFrameIndex])

  // Draw live bounding boxes & ball trajectory onto the overlay canvas
  useEffect(() => {
    const canvas = canvasRef.current
    const vid = primaryVideoRef.current
    if (!canvas || !vid) return
    const ctx = canvas.getContext('2d')
    if (!ctx) return

    const cw = canvas.clientWidth
    const ch = canvas.clientHeight
    if (canvas.width !== cw || canvas.height !== ch) {
      canvas.width = cw
      canvas.height = ch
    }
    ctx.clearRect(0, 0, cw, ch)

    if (!showOverlay || !tracksPayload) return
    const srcW = Number(tracksPayload.source_resolution?.width || video?.width || vid.videoWidth || cw)
    const srcH = Number(tracksPayload.source_resolution?.height || video?.height || vid.videoHeight || ch)
    if (!srcW || !srcH) return

    const scale = Math.min(cw / srcW, ch / srcH)
    const drawW = srcW * scale
    const drawH = srcH * scale
    const offsetX = (cw - drawW) / 2
    const offsetY = (ch - drawH) / 2

    activeFramePlayers.forEach((p) => {
      if (!Array.isArray(p.bbox) || p.bbox.length !== 4) return
      const [x1, y1, x2, y2] = p.bbox
      const rx = offsetX + x1 * scale
      const ry = offsetY + y1 * scale
      const rw = (x2 - x1) * scale
      const rh = (y2 - y1) * scale
      const color = ROLE_COLOR[p.role] || '#29C9D8'

      ctx.strokeStyle = color
      ctx.lineWidth = 2
      ctx.strokeRect(rx, ry, rw, rh)

      const label = `#${p.track_id} ${p.role || ''} ${p.confidence ? `${Math.round(p.confidence * 100)}%` : ''}`.trim()
      ctx.font = '600 11px Inter, sans-serif'
      const textW = ctx.measureText(label).width + 10
      ctx.fillStyle = 'rgba(8, 13, 25, 0.82)'
      ctx.fillRect(rx, Math.max(0, ry - 20), textW, 18)
      ctx.fillStyle = color
      ctx.fillText(label, rx + 5, Math.max(12, ry - 7))
    })

    // Recent ball trail (last 10 frames)
    const trail = []
    for (let f = Math.max(0, currentFrameIndex - 10); f <= currentFrameIndex; f += 1) {
      const obs = ballMap.get(f)
      if (obs && obs.length) trail.push(obs[0])
    }
    if (trail.length > 1) {
      ctx.beginPath()
      ctx.strokeStyle = '#FF647C'
      ctx.lineWidth = 2.5
      trail.forEach((b, idx) => {
        const bx = offsetX + b.center_px[0] * scale
        const by = offsetY + b.center_px[1] * scale
        if (idx === 0) ctx.moveTo(bx, by)
        else ctx.lineTo(bx, by)
      })
      ctx.stroke()
    }
    activeFrameBalls.forEach((b) => {
      const bx = offsetX + b.center_px[0] * scale
      const by = offsetY + b.center_px[1] * scale
      ctx.beginPath()
      ctx.arc(bx, by, 6, 0, Math.PI * 2)
      ctx.fillStyle = '#FF647C'
      ctx.fill()
      ctx.strokeStyle = '#FFFFFF'
      ctx.lineWidth = 1.5
      ctx.stroke()
    })
  }, [showOverlay, tracksPayload, activeFramePlayers, activeFrameBalls, currentFrameIndex, ballMap, video])

  const syncPlayPause = () => {
    const v1 = primaryVideoRef.current
    const v2 = secondaryVideoRef.current
    if (!v1) return
    if (v1.paused) {
      v1.play().catch(() => {})
      if (v2) {
        v2.currentTime = v1.currentTime
        v2.play().catch(() => {})
      }
      setIsPlaying(true)
    } else {
      v1.pause()
      if (v2) v2.pause()
      setIsPlaying(false)
    }
  }

  const seekTo = (t) => {
    const clamped = Math.max(0, Math.min(playerDuration || 9999, t))
    if (primaryVideoRef.current) primaryVideoRef.current.currentTime = clamped
    if (secondaryVideoRef.current) secondaryVideoRef.current.currentTime = clamped
    setCurrentTime(clamped)
  }

  const stepFrames = (delta) => {
    if (primaryVideoRef.current && !primaryVideoRef.current.paused) {
      primaryVideoRef.current.pause()
      if (secondaryVideoRef.current) secondaryVideoRef.current.pause()
      setIsPlaying(false)
    }
    seekTo(currentTime + delta / fps)
  }

  const changeRate = (rate) => {
    setPlaybackRate(rate)
    if (primaryVideoRef.current) primaryVideoRef.current.playbackRate = rate
    if (secondaryVideoRef.current) secondaryVideoRef.current.playbackRate = rate
  }

  const toggleFullscreen = () => {
    const el = playerShellRef.current
    if (!el) return
    if (!document.fullscreenElement) el.requestFullscreen?.().catch(() => {})
    else document.exitFullscreen?.().catch(() => {})
  }

  const startTracking = async () => {
    setTrackError('')
    try {
      const response = await fetch(`${VIDEO_API}/${encodeURIComponent(id)}/track`, { method: 'POST' })
      if (!response.ok) {
        const body = await response.json().catch(() => ({}))
        throw new Error(body.detail || `Server returned ${response.status}`)
      }
      await loadVideo()
    } catch (error) {
      setTrackError(`Could not start player tracking: ${error.message}`)
    }
  }

  const overrideRole = async (trackId, role) => {
    setTrackError('')
    try {
      const response = await fetch(
        `${VIDEO_API}/${encodeURIComponent(id)}/tracks/${encodeURIComponent(trackId)}/role`,
        {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ role }),
        },
      )
      if (!response.ok) {
        const body = await response.json().catch(() => ({}))
        throw new Error(body.detail || `Server returned ${response.status}`)
      }
      await loadVideo()
    } catch (error) {
      setTrackError(`Could not override track role: ${error.message}`)
    }
  }

  const renderTracking = async () => {
    setTrackError('')
    try {
      const response = await fetch(`${VIDEO_API}/${encodeURIComponent(id)}/tracking/render`, { method: 'POST' })
      if (!response.ok) {
        const body = await response.json().catch(() => ({}))
        throw new Error(body.detail || `Server returned ${response.status}`)
      }
      await loadVideo()
    } catch (error) {
      setTrackError(`Could not render annotated tracking video: ${error.message}`)
    }
  }

  const reprocess = async () => {
    setBusyAction('reprocess')
    setActionError('')
    try {
      const response = await fetch(
        `${VIDEO_API}/${encodeURIComponent(id)}/reprocess?mode=${encodeURIComponent(reprocessMode)}`,
        { method: 'POST' },
      )
      if (!response.ok) {
        const body = await response.json().catch(() => ({}))
        throw new Error(body.detail || `Server returned ${response.status}`)
      }
      await loadVideo()
    } catch (error) {
      setActionError(`Could not reprocess video: ${error.message}`)
    } finally {
      setBusyAction('')
    }
  }

  const applyShotSelection = async () => {
    setBusyAction('shots')
    setActionError('')
    try {
      const response = await fetch(`${VIDEO_API}/${encodeURIComponent(id)}/shots`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          shots: shotDrafts.map((shot, index) => ({
            index,
            label: shot.label,
            keep: shot.keep,
          })),
        }),
      })
      if (!response.ok) {
        const body = await response.json().catch(() => ({}))
        throw new Error(body.detail || `Server returned ${response.status}`)
      }
      setShotEditsDirty(false)
      await loadVideo()
    } catch (error) {
      setActionError(`Could not apply shot selection: ${error.message}`)
    } finally {
      setBusyAction('')
    }
  }

  const deleteVideo = async () => {
    if (!window.confirm('This permanently deletes the video and its frames. Continue?')) return
    setDeleteBusy(true)
    setActionError('')
    try {
      const response = await fetch(`${VIDEO_API}/${encodeURIComponent(id)}`, { method: 'DELETE' })
      if (!response.ok) {
        const body = await response.json().catch(() => ({}))
        throw new Error(body.detail || `Server returned ${response.status}`)
      }
      navigate('/videos', { replace: true })
    } catch (error) {
      setActionError(`Could not delete video: ${error.message}`)
    } finally {
      setDeleteBusy(false)
    }
  }

  const updateShotDraft = (index, updates) => {
    setShotDrafts((drafts) => drafts.map((shot, shotIndex) => (
      shotIndex === index ? { ...shot, ...updates } : shot
    )))
    setShotEditsDirty(true)
  }

  const downloadReport = () => {
    if (!video) return
    const report = {
      video_id: video.id,
      filename: video.filename,
      duration_s: video.duration_s,
      fps: video.fps,
      resolution: video.resolution,
      mode: video.mode,
      main_camera_percent: video.main_camera_percent,
      shots: video.shots,
      tracks_summary: video.tracks_summary,
      tracks: video.tracks,
      delivery_analytics: video.delivery_analytics,
      model_device: video.model_device,
    }
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `aicric-cv-report-${video.id}.json`
    a.click()
    URL.revokeObjectURL(url)
  }

  if (loading) return <Skeleton rows={6} />
  if (loadError) return <ErrorState title="Could not load video" text={loadError} onRetry={loadVideo} />
  if (!video) return <EmptyState title="Video not found" text="This video record may have been deleted." to="/videos" action="Back to Video Lab" />

  const shots = Array.isArray(video.shots) ? video.shots : []
  const duration = Number(video.duration ?? video.duration_s ?? 0)
  const timelineDuration = duration || Math.max(0, ...shots.map((shot) => Number(shot.end_s || 0)))
  const trackingStatus = video.tracking?.status
  const trackingBusy = ['pending', 'processing'].includes(trackingStatus)
  const trackableShots = video.filter_bypassed ? shots : shots.filter((shot) => shot.label === 'main_camera')
  const frameRecords = Array.isArray(video.frames) && video.frames.length
    ? video.frames
    : (video.frame_urls || []).map((url, index) => ({
        filename: `frame-${index + 1}`,
        frame_index: null,
        shot_label: null,
        url,
      }))
  const frameLabels = [...new Set(frameRecords.map((frame) => frame.shot_label).filter(Boolean))]
  const effectiveFrameFilter = frameLabelFilter === 'all' || frameLabels.includes(frameLabelFilter) ? frameLabelFilter : 'all'
  const visibleFrames = frameRecords.filter((frame) => effectiveFrameFilter === 'all' || frame.shot_label === effectiveFrameFilter)
  const timelineLabels = [...new Set(shots.map((shot) => shot.label))]

  const sourceVideoUrl = `${VIDEO_API}/${encodeURIComponent(id)}/source`
  const primarySrc = viewMode === 'original' ? sourceVideoUrl : (video.annotated_video_url || sourceVideoUrl)

  return (
    <div className="video-details">
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
        <Link to="/videos" className="ghost-button" style={{ minHeight: 34, padding: '6px 12px' }}>
          <ArrowLeft size={15} aria-hidden="true" />
          Back to Video Lab
        </Link>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
          <button type="button" className="ghost-button" style={{ minHeight: 34, padding: '6px 12px' }} onClick={downloadReport}>
            <Download size={14} aria-hidden="true" />
            Export CV Report (JSON)
          </button>
          {video.annotated_video_url && (
            <a href={video.annotated_video_url} download={`aicric-annotated-${video.id}.mp4`} className="ghost-button" style={{ minHeight: 34, padding: '6px 12px' }}>
              <Film size={14} aria-hidden="true" />
              Export Annotated MP4
            </a>
          )}
        </div>
      </div>

      <GlassCard>
        <div className="video-detail-heading">
          <div>
            <h1>{video.filename || video.id}</h1>
            <p className="muted" style={{ margin: 0 }}>
              Uploaded {video.created_at ? new Date(video.created_at).toLocaleString() : 'date unavailable'}
            </p>
          </div>
          <div className="video-detail-badges">
            <span className={`video-status video-status--${video.status}`}>{STATUS_LABEL[video.status] || video.status}</span>
            <span className="video-mode-badge">Mode: {video.mode || 'auto'}</span>
            {trackingStatus && (
              <Badge tone={trackingStatus === 'completed' ? 'green' : trackingStatus === 'failed' ? 'red' : 'gold'}>
                Tracking: {trackingStatus}
              </Badge>
            )}
            {video.filter_bypassed && <span className="filter-bypass-badge">Filter bypassed</span>}
            {video.manually_edited && <span className="video-edited-badge">Manually edited</span>}
          </div>
        </div>

        <div className="stats" style={{ marginTop: 16, marginBottom: 0 }}>
          <StatCard label="Resolution" value={video.resolution?.width && video.resolution?.height ? `${video.resolution.width}×${video.resolution.height}` : '—'} />
          <StatCard label="Frame rate" value={video.fps ? `${Number(video.fps).toFixed(1)} fps` : '—'} />
          <StatCard label="Duration" value={formatDuration(video.duration ?? video.duration_s)} />
          <StatCard label="Main camera" value={video.filter_bypassed ? 'Bypassed' : video.metadata_available ? `${Number(video.main_camera_percent || 0).toFixed(1)}%` : '—'} />
          <StatCard label="Kept / Rejected" value={`${video.kept_frame_count ?? 0} / ${video.rejected_frame_count ?? 0}`} />
        </div>
      </GlassCard>

      {video.error && <div className="error-state" role="alert">{video.error}</div>}
      {video.warning && (
        <p className="video-warning" role="status">
          {video.warning} Switch modes below and reprocess to include different shots.
        </p>
      )}
      {video.duplicate_of && (
        <p className="video-warning" role="status">
          {video.duplicate_warning || `Duplicate upload of video ${video.duplicate_of} (same SHA-256).`}
        </p>
      )}
      {actionError && <p className="video-action-error" role="alert">{actionError}</p>}

      {/* PRO COMPUTER VISION VIDEO WORKSPACE */}
      <GlassCard>
        <SectionHeader
          eyebrow="INTERACTIVE CV PLAYER"
          title="Original vs Analysed Video Workspace"
          action={
            <div className="tabs">
              {video.annotated_video_url && (
                <button className={viewMode === 'annotated' ? 'active' : ''} onClick={() => setViewMode('annotated')}>
                  Analysed
                </button>
              )}
              <button className={viewMode === 'original' ? 'active' : ''} onClick={() => setViewMode('original')}>
                Original
              </button>
              {video.annotated_video_url && (
                <button className={viewMode === 'split' ? 'active' : ''} onClick={() => setViewMode('split')}>
                  <SplitSquareHorizontal size={13} style={{ marginRight: 5, verticalAlign: 'middle' }} />
                  Split View
                </button>
              )}
            </div>
          }
        />

        <div className="cv-player-shell" ref={playerShellRef}>
          <div className="cv-player-toolbar">
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
              <Badge tone="cyan">Frame #{currentFrameIndex}</Badge>
              <Badge tone="purple">{currentTime.toFixed(2)}s / {(playerDuration || duration || 0).toFixed(2)}s</Badge>
              {tracksPayload && (
                <button
                  type="button"
                  className={showOverlay ? 'gradient-button gradient-button--small' : 'ghost-button'}
                  style={{ minHeight: 32, padding: '4px 10px', fontSize: '0.8rem' }}
                  onClick={() => setShowOverlay((v) => !v)}
                >
                  {showOverlay ? <Eye size={14} /> : <EyeOff size={14} />}
                  {showOverlay ? 'Overlay On' : 'Overlay Off'}
                </button>
              )}
            </div>
            <div style={{ display: 'flex', gap: 6, alignItems: 'center', flexWrap: 'wrap' }}>
              <span className="muted" style={{ fontSize: '0.8rem' }}>Speed:</span>
              {[0.25, 0.5, 1, 1.5, 2].map((r) => (
                <button
                  key={r}
                  type="button"
                  onClick={() => changeRate(r)}
                  style={{
                    padding: '3px 8px',
                    fontSize: '0.78rem',
                    borderColor: playbackRate === r ? 'var(--brand-cyan)' : undefined,
                    background: playbackRate === r ? 'rgba(41,201,216,0.16)' : undefined,
                  }}
                >
                  {r}x
                </button>
              ))}
              <button type="button" onClick={toggleFullscreen} title="Fullscreen" style={{ padding: '4px 8px' }}>
                <Maximize size={14} />
              </button>
            </div>
          </div>

          <div className={`cv-stage-grid ${viewMode === 'split' && video.annotated_video_url ? 'cv-stage-grid--split' : ''}`}>
            <div className="cv-video-frame">
              <video
                ref={primaryVideoRef}
                src={primarySrc}
                preload="metadata"
                onLoadedMetadata={(e) => setPlayerDuration(e.currentTarget.duration || 0)}
                onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
                onPlay={() => setIsPlaying(true)}
                onPause={() => setIsPlaying(false)}
                onEnded={() => setIsPlaying(false)}
              />
              <canvas ref={canvasRef} className="cv-video-canvas" />
              <span className="cv-video-label">
                {viewMode === 'original' ? 'Original Source' : 'Analysed + Overlay'}
              </span>
            </div>

            {viewMode === 'split' && video.annotated_video_url && (
              <div className="cv-video-frame">
                <video
                  ref={secondaryVideoRef}
                  src={sourceVideoUrl}
                  muted
                  preload="metadata"
                />
                <span className="cv-video-label">Original Source (Synced)</span>
              </div>
            )}
          </div>

          <div className="cv-transport">
            <button type="button" className="gradient-button gradient-button--small" onClick={syncPlayPause} aria-label={isPlaying ? 'Pause' : 'Play'}>
              {isPlaying ? <Pause size={15} /> : <Play size={15} />}
            </button>
            <button type="button" onClick={() => stepFrames(-5)} title="Back 5 frames">-5f</button>
            <button type="button" onClick={() => stepFrames(-1)} title="Previous frame"><SkipBack size={14} /></button>
            <button type="button" onClick={() => stepFrames(1)} title="Next frame"><SkipForward size={14} /></button>
            <button type="button" onClick={() => stepFrames(5)} title="Forward 5 frames">+5f</button>
            <input
              type="range"
              className="cv-scrubber"
              min={0}
              max={playerDuration || duration || 1}
              step={1 / fps}
              value={currentTime}
              onChange={(e) => seekTo(Number(e.target.value))}
              aria-label="Video timeline scrubber"
            />
          </div>

          {tracksPayload && (
            <div style={{ display: 'grid', gap: 8, padding: 12, borderRadius: 10, background: 'var(--bg-card)', border: '1px solid var(--border-subtle)' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                <strong style={{ fontSize: '0.88rem' }}>
                  Frame #{currentFrameIndex} Detections ({activeFramePlayers.length} players, {activeFrameBalls.length} ball)
                </strong>
                <span className="muted" style={{ fontSize: '0.78rem' }}>
                  Model: {video.model_device?.model || 'YOLOv8'} · Device: {video.model_device?.device || 'cpu'}
                </span>
              </div>
              {activeFramePlayers.length > 0 ? (
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                  {activeFramePlayers.map((p) => (
                    <span
                      key={p.track_id}
                      className="tag"
                      style={{ borderColor: ROLE_COLOR[p.role] || 'var(--border-subtle)', color: 'var(--text-primary)' }}
                    >
                      #{p.track_id} {p.role} ({Math.round((p.confidence || 0) * 100)}%)
                      {p.speed_px_s ? ` · ${Math.round(p.speed_px_s)} px/s` : ''}
                    </span>
                  ))}
                </div>
              ) : (
                <span className="muted" style={{ fontSize: '0.8rem' }}>No tracked players recorded in this frame window.</span>
              )}
            </div>
          )}
        </div>
      </GlassCard>

      {/* PLAYER & BALL TRACKING CONTROLS + ANALYTICS */}
      <GlassCard>
        <SectionHeader
          eyebrow="YOLO + BYTETRACK PIPELINE"
          title="Player Detection & Ball Tracking"
          action={
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              {video.annotated_video_url && (
                <button type="button" onClick={renderTracking} disabled={trackingBusy}>
                  <RefreshCw size={14} style={{ marginRight: 5, verticalAlign: 'middle' }} />
                  Re-render Video
                </button>
              )}
              <button
                className="gradient-button gradient-button--small"
                onClick={startTracking}
                disabled={video.status !== 'completed' || trackableShots.length === 0 || trackingBusy}
              >
                <Activity size={15} aria-hidden="true" />
                {trackingBusy ? 'Analysing…' : trackingStatus === 'completed' ? 'Run Analysis Again' : 'Analyze Players & Ball'}
              </button>
            </div>
          }
        />

        {trackingBusy && (
          <div aria-label="Tracking progress" style={{ marginBottom: 14 }}>
            <progress max="100" value={Number(video.tracking?.percent || 5)} style={{ width: '100%' }} />
            <p className="muted">{video.tracking?.stage || 'Starting'} · {Number(video.tracking?.percent || 5)}%</p>
          </div>
        )}
        {video.tracking?.error && <p className="error" role="alert">{video.tracking.error}</p>}
        {trackError && <p className="error" role="alert">{trackError}</p>}
        {Array.isArray(video.tracks_summary?.warnings) && video.tracks_summary.warnings.map((w) => (
          <p className="video-warning" role="status" key={w}>{w}</p>
        ))}

        {video.tracks_summary && trackingStatus === 'completed' && (
          <div className="stats" style={{ marginTop: 12 }}>
            <StatCard label="Tracked players" value={video.tracks_summary.count ?? 0} />
            <StatCard label="Unique track IDs" value={video.tracks_summary.unique_track_ids ?? '—'} />
            <StatCard label="Mean frames/track" value={video.tracks_summary.mean_frames_per_track ?? '—'} />
            <StatCard label="Ball candidates" value={video.delivery_analytics?.delivery_count ?? 0} />
          </div>
        )}

        {video.delivery_analytics && (
          <div style={{ marginTop: 12 }}>
            <h3>Heuristic Delivery &amp; Event Candidates</h3>
            <p className="muted">
              Status: {video.delivery_analytics.status || 'unavailable'} · {video.delivery_analytics.delivery_count ?? 0} trajectory candidates
            </p>
            {Array.isArray(video.delivery_analytics.warnings) && (
              <ul className="muted" style={{ fontSize: '0.84rem' }}>
                {video.delivery_analytics.warnings.map((warning) => <li key={warning}>{warning}</li>)}
              </ul>
            )}
            {Array.isArray(video.delivery_analytics.deliveries) && video.delivery_analytics.deliveries.length > 0 && (
              <div className="table-wrap">
                <table className="table">
                  <thead>
                    <tr>
                      <th>Candidate</th>
                      <th>Visible time</th>
                      <th>Ball obs</th>
                      <th>Peak speed (px/s)</th>
                      <th>Candidate events</th>
                      <th>Jump</th>
                    </tr>
                  </thead>
                  <tbody>
                    {video.delivery_analytics.deliveries.map((delivery) => (
                      <tr key={`${delivery.ball_track_id}-${delivery.index}`}>
                        <td><strong>#{delivery.index}</strong></td>
                        <td>{Number(delivery.start_s).toFixed(2)}–{Number(delivery.end_s).toFixed(2)} s</td>
                        <td>{delivery.observations}</td>
                        <td>{Number(delivery.peak_speed_px_s).toFixed(1)}</td>
                        <td>
                          {delivery.events?.length
                            ? delivery.events.map((ev) => (
                                <div key={`${ev.type}-${ev.frame_index}`}>
                                  <Badge tone="cyan">{ev.category}</Badge>{' '}
                                  {ev.type.replaceAll('_', ' ')} ({Math.round(Number(ev.confidence) * 100)}%)
                                </div>
                              ))
                            : <span className="muted">No event candidate</span>}
                        </td>
                        <td>
                          <button type="button" onClick={() => seekTo(Number(delivery.start_s || 0))}>
                            Seek
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}

        {Array.isArray(video.tracks) && video.tracks.length > 0 && (
          <div className="table-wrap" style={{ marginTop: 18 }}>
            <h3>Tracked Players &amp; Role Assignment (Editable)</h3>
            <table className="table">
              <thead>
                <tr><th>Track ID</th><th>Role</th><th>Confidence</th><th>Reason</th><th>Frames seen</th></tr>
              </thead>
              <tbody>
                {video.tracks.map((track) => (
                  <tr key={track.id}>
                    <td><strong>#{track.id}</strong></td>
                    <td>
                      <select value={track.role || 'fielder'} onChange={(event) => overrideRole(track.id, event.target.value)}>
                        <option value="bowler">Bowler</option>
                        <option value="batter">Batter</option>
                        <option value="wicketkeeper">Wicketkeeper</option>
                        <option value="fielder">Fielder</option>
                        <option value="umpire">Umpire</option>
                        <option value="other">Other</option>
                      </select>
                    </td>
                    <td>{track.role_confidence == null ? '—' : `${Math.round(Number(track.role_confidence) * 100)}%`}</td>
                    <td className="muted">{track.reason || '—'}</td>
                    <td>{track.frames_seen ?? '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </GlassCard>

      {/* SHOT TIMELINE & REPROCESSING */}
      <GlassCard>
        <SectionHeader eyebrow="SHOT CLASSIFICATION" title="Shot Timeline &amp; Filtering" />
        <div className="video-detail-actions" style={{ marginBottom: 16 }}>
          <label>
            Reprocess with mode
            <select value={reprocessMode} onChange={(event) => setReprocessMode(event.target.value)}>
              <option value="strict">Strict</option>
              <option value="auto">Auto</option>
              <option value="all">All shots</option>
            </select>
          </label>
          <p className="muted" style={{ margin: 0 }}>{MODE_DESCRIPTION[reprocessMode]}</p>
          <div className="video-action-buttons">
            <button
              type="button"
              onClick={reprocess}
              disabled={Boolean(busyAction) || ['pending', 'processing'].includes(video.status)}
            >
              {busyAction === 'reprocess' ? 'Reprocessing…' : 'Reprocess video'}
            </button>
            <button className="video-delete-button" type="button" onClick={deleteVideo} disabled={deleteBusy}>
              <Trash2 size={14} style={{ marginRight: 5, verticalAlign: 'middle' }} />
              {deleteBusy ? 'Deleting…' : 'Delete video'}
            </button>
          </div>
        </div>

        {shots.length === 0 ? (
          <p className="muted">No shot results are available yet.</p>
        ) : (
          <>
            <div className="shot-timeline" aria-label="Shot timeline">
              {shots.map((shot, index) => {
                const start = Number(shot.start_s || 0)
                const end = Number(shot.end_s || start)
                const width = timelineDuration > 0 ? Math.max(0.5, ((end - start) / timelineDuration) * 100) : 0
                const reason = shotReasonLabel(shot)
                const title = `${LABEL_TITLE[shot.label] || shot.label} — ${reason} (${start.toFixed(2)}s–${end.toFixed(2)}s)`
                return (
                  <div
                    key={`${shot.start_s}-${index}`}
                    className={`shot-segment shot-segment--${shot.label}`}
                    style={{ width: `${width}%`, cursor: 'pointer' }}
                    title={title}
                    onClick={() => seekTo(start)}
                  />
                )
              })}
            </div>
            <div className="shot-legend">
              {timelineLabels.map((label) => (
                <span key={label}>
                  <i className={`shot-key shot-key--${label}`} />
                  {LABEL_TITLE[label] || label}
                </span>
              ))}
            </div>
            <div className="shot-list">
              {shots.map((shot, index) => (
                <div className="shot-row" key={`${shot.start_s}-${index}`}>
                  <button type="button" style={{ padding: '4px 8px', fontSize: '0.8rem' }} onClick={() => seekTo(Number(shot.start_s || 0))}>
                    {Number(shot.start_s || 0).toFixed(2)}s–{Number(shot.end_s || 0).toFixed(2)}s
                  </button>
                  <div className="shot-edit-controls">
                    <label>
                      Label
                      <select
                        value={shotDrafts[index]?.label || shot.label}
                        onChange={(event) => updateShotDraft(index, { label: event.target.value })}
                      >
                        {Object.entries(LABEL_TITLE).map(([label, title]) => (
                          <option key={label} value={label}>{title}</option>
                        ))}
                      </select>
                    </label>
                    <label className="shot-keep-control">
                      <input
                        type="checkbox"
                        checked={shotDrafts[index]?.keep ?? shot.keep !== false}
                        onChange={(event) => updateShotDraft(index, { keep: event.target.checked })}
                      />
                      Keep shot
                    </label>
                  </div>
                  <span className="muted">{shotReasonLabel(shot)}</span>
                </div>
              ))}
            </div>
            <button
              type="button"
              style={{ marginTop: 12 }}
              onClick={applyShotSelection}
              disabled={!shotEditsDirty || Boolean(busyAction) || ['pending', 'processing'].includes(video.status)}
            >
              {busyAction === 'shots' ? 'Applying selection…' : 'Apply selection'}
            </button>
          </>
        )}
      </GlassCard>

      <GlassCard>
        <SectionHeader eyebrow="FRAME GALLERY" title="Kept Frames" />
        <label className="frame-label-filter">
          Filter frames by shot label
          <select
            value={effectiveFrameFilter}
            onChange={(event) => setFrameLabelFilter(event.target.value)}
            disabled={frameLabels.length === 0}
          >
            <option value="all">All labels</option>
            {frameLabels.map((label) => (
              <option key={label} value={label}>{LABEL_TITLE[label] || label}</option>
            ))}
          </select>
        </label>
        {visibleFrames.length ? (
          <div className="video-frame-grid">
            {visibleFrames.map((frame, index) => (
              <figure key={frame.url}>
                <img src={frame.url} alt={`Kept frame ${index + 1} from ${video.filename || video.id}`} loading="lazy" />
                <figcaption>
                  Frame {frame.frame_index ?? index + 1}
                  {frame.shot_label && ` · ${LABEL_TITLE[frame.shot_label] || frame.shot_label}`}
                </figcaption>
              </figure>
            ))}
          </div>
        ) : (
          <p className="muted">No filtered frames are available.</p>
        )}
      </GlassCard>
    </div>
  )
}
