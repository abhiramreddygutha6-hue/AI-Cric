import { useCallback, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Film, Play, RefreshCw, Trash2, UploadCloud } from 'lucide-react'
import { Badge, EmptyState, ErrorState, GlassCard, SectionHeader } from '../components/Premium.jsx'

const VIDEO_API = '/api/videos'

const STATUS_LABEL = {
  pending: 'Pending',
  processing: 'Processing',
  completed: 'Completed',
  failed: 'Failed',
}

const MODE_DESCRIPTION = {
  strict: 'Keep only main-camera shots for clean delivery analysis.',
  auto: 'Keep all usable shots except crowd, graphics, and replays.',
  all: 'Keep every detected shot, including crowd and replay footage.',
}

function fmtDuration(s) {
  if (s == null) return '—'
  return s >= 60 ? `${Math.floor(s / 60)} min ${Math.round(s % 60)} sec` : `${Number(s).toFixed(1)} sec`
}

export default function VideoUpload() {
  const [videos, setVideos] = useState([])
  const [uploads, setUploads] = useState([])
  const [previews, setPreviews] = useState([])
  const [over, setOver] = useState(false)
  const [loadError, setLoadError] = useState('')
  const [mode, setMode] = useState('auto')
  const [deleteBusyId, setDeleteBusyId] = useState(null)
  const [deleteError, setDeleteError] = useState('')
  const inputRef = useRef(null)

  const loadVideos = useCallback(async () => {
    try {
      const res = await fetch(VIDEO_API)
      if (!res.ok) throw new Error(`Server returned ${res.status}`)
      const body = await res.json()
      if (!Array.isArray(body)) throw new Error('The video list response was not an array.')
      setVideos(body)
      setLoadError('')
    } catch (e) {
      setLoadError(`Could not load videos: ${e.message}`)
    }
  }, [])

  useEffect(() => {
    loadVideos()
  }, [loadVideos])

  useEffect(() => {
    const busy = videos.some(
      (v) => v.status === 'pending' || v.status === 'processing' || ['pending', 'processing'].includes(v.tracking?.status),
    )
    if (!busy) return undefined
    const t = setInterval(loadVideos, 2000)
    return () => clearInterval(t)
  }, [videos, loadVideos])

  useEffect(() => {
    return () => {
      previews.forEach((p) => URL.revokeObjectURL(p.url))
    }
  }, [previews])

  const patchUpload = (key, patch) =>
    setUploads((list) => list.map((u) => (u.key === key ? { ...u, ...patch } : u)))

  const uploadFile = (file) => {
    const key = `${file.name}-${Date.now()}-${Math.random()}`
    const previewUrl = URL.createObjectURL(file)
    setPreviews((prev) => [{ key, name: file.name, url: previewUrl, sizeMb: (file.size / (1024 * 1024)).toFixed(1) }, ...prev].slice(0, 3))
    setUploads((list) => [...list, { key, name: file.name, pct: 0, error: '', warning: '' }])

    const form = new FormData()
    form.append('file', file)
    form.append('mode', mode)
    const xhr = new XMLHttpRequest()
    xhr.open('POST', VIDEO_API)
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) patchUpload(key, { pct: Math.round((e.loaded / e.total) * 100) })
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          const body = JSON.parse(xhr.responseText)
          if (body.duplicate) {
            patchUpload(key, {
              pct: 100,
              warning: body.warning || 'This video matches an earlier upload.',
            })
          } else {
            setUploads((list) => list.filter((u) => u.key !== key))
          }
          loadVideos()
        } catch (e) {
          patchUpload(key, { error: `Upload response could not be read: ${e.message}` })
        }
      } else {
        let msg = `Upload failed (${xhr.status}).`
        try {
          const body = JSON.parse(xhr.responseText)
          if (body.detail) msg = typeof body.detail === 'string' ? body.detail : msg
        } catch {
          /* keep default */
        }
        patchUpload(key, { error: msg })
      }
    }
    xhr.onerror = () =>
      patchUpload(key, { error: 'Could not reach the backend on http://localhost:8000. Check that it is running.' })
    xhr.send(form)
  }

  const deleteVideo = async (video) => {
    if (!window.confirm('This permanently deletes the video, extracted frames, and tracking outputs. Continue?')) return
    setDeleteBusyId(video.id)
    setDeleteError('')
    try {
      const response = await fetch(`${VIDEO_API}/${encodeURIComponent(video.id)}`, { method: 'DELETE' })
      if (!response.ok) {
        let detail = `Server returned ${response.status}`
        try {
          const body = await response.json()
          if (body.detail) detail = body.detail
        } catch {
          /* ignore */
        }
        throw new Error(detail)
      }
      setVideos((list) => list.filter((item) => item.id !== video.id))
    } catch (error) {
      setDeleteError(`Could not delete ${video.filename || video.id}: ${error.message}`)
    } finally {
      setDeleteBusyId(null)
    }
  }

  const handleFiles = (fileList) => {
    Array.from(fileList || []).forEach((f) => {
      if (f.type.startsWith('video/') || /\.(mp4|mov|avi|mkv|webm)$/i.test(f.name)) uploadFile(f)
      else setUploads((l) => [...l, { key: f.name + Date.now(), name: f.name, pct: 0, error: 'Unsupported format. Use MP4, MOV, AVI, MKV, or WebM.' }])
    })
    if (inputRef.current) inputRef.current.value = ''
  }

  return (
    <div className="premium-page">
      <SectionHeader
        eyebrow="COMPUTER VISION WORKSPACE"
        title="Video Intelligence Lab"
        action={
          <button type="button" className="ghost-button" onClick={loadVideos}>
            <RefreshCw size={15} aria-hidden="true" />
            Refresh
          </button>
        }
      />
      <p className="lede">
        Upload a cricket match clip to run automated shot classification, main-camera filtering, YOLOv8 player detection, ByteTrack multi-object tracking, and ball trajectory heuristics.
      </p>

      <GlassCard>
        <div className="grid-2" style={{ alignItems: 'start' }}>
          <div style={{ display: 'grid', gap: 14 }}>
            <label style={{ display: 'grid', gap: 6, fontSize: '0.86rem', fontWeight: 600 }}>
              Camera Preprocessing Mode
              <select value={mode} onChange={(event) => setMode(event.target.value)}>
                <option value="strict">Strict (Main camera only)</option>
                <option value="auto">Auto (Exclude crowd, graphics, replays)</option>
                <option value="all">All shots (Keep every frame)</option>
              </select>
              <span className="muted" style={{ fontWeight: 400 }}>{MODE_DESCRIPTION[mode]}</span>
            </label>

            <label
              style={{
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                justifyContent: 'center',
                gap: 8,
                minHeight: 170,
                padding: 24,
                textAlign: 'center',
                cursor: 'pointer',
                borderRadius: 14,
                border: `2px dashed ${over ? 'var(--brand-cyan)' : 'var(--border-strong)'}`,
                background: over ? 'rgba(41, 201, 216, 0.10)' : 'var(--bg-secondary)',
                transition: 'border-color 0.15s, background 0.15s',
              }}
              onDragOver={(e) => { e.preventDefault(); setOver(true) }}
              onDragLeave={() => setOver(false)}
              onDrop={(e) => { e.preventDefault(); setOver(false); handleFiles(e.dataTransfer.files) }}
            >
              <input
                ref={inputRef}
                type="file"
                accept="video/*"
                multiple
                style={{ position: 'absolute', width: 1, height: 1, opacity: 0, pointerEvents: 'none' }}
                onChange={(e) => handleFiles(e.target.files)}
              />
              <UploadCloud size={32} color="var(--brand-cyan)" aria-hidden="true" />
              <strong style={{ fontSize: '1.02rem' }}>Drop match video clips here or browse files</strong>
              <span className="muted" style={{ fontSize: '0.84rem' }}>MP4, MOV, AVI, MKV, or WebM</span>
            </label>
          </div>

          <div style={{ display: 'grid', gap: 10 }}>
            <div className="section-eyebrow">Local Upload Preview</div>
            {previews.length === 0 ? (
              <div className="empty-state" style={{ padding: 24 }}>
                <Film size={24} color="var(--text-muted)" aria-hidden="true" />
                <p style={{ margin: '8px 0 0' }}>Select a clip to preview it here while uploading.</p>
              </div>
            ) : (
              previews.map((p) => (
                <div key={p.key} style={{ borderRadius: 12, overflow: 'hidden', border: '1px solid var(--border-subtle)', background: 'var(--bg-secondary)' }}>
                  <video src={p.url} controls muted preload="metadata" style={{ width: '100%', maxHeight: 190, background: '#000', display: 'block' }} />
                  <div style={{ padding: '6px 10px', fontSize: '0.8rem', display: 'flex', justifyContent: 'space-between' }}>
                    <span>{p.name}</span>
                    <span className="muted">{p.sizeMb} MB</span>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {uploads.length > 0 && (
          <ul style={{ margin: '16px 0 0', padding: 0, listStyle: 'none', display: 'grid', gap: 10 }}>
            {uploads.map((u) => (
              <li key={u.key} style={{ padding: 12, borderRadius: 10, background: 'var(--bg-secondary)', border: '1px solid var(--border-subtle)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.9rem' }}>
                  <span>{u.name}</span>
                  <span>{u.error ? 'Failed' : u.warning ? 'Duplicate' : `${u.pct}%`}</span>
                </div>
                {!u.error && !u.warning && (
                  <div style={{ height: 6, borderRadius: 3, marginTop: 8, overflow: 'hidden', background: 'var(--border-subtle)' }} role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={u.pct}>
                    <div style={{ width: `${u.pct}%`, height: '100%', background: 'linear-gradient(90deg, var(--brand-cyan), var(--brand-blue))' }} />
                  </div>
                )}
                {u.error && <div className="error" style={{ marginTop: 6 }}>{u.error}</div>}
                {u.warning && <div className="video-warning" style={{ marginTop: 6 }}>{u.warning}</div>}
              </li>
            ))}
          </ul>
        )}
      </GlassCard>

      {loadError && <ErrorState title="Could not load videos" text={loadError} />}
      {deleteError && (
        <div className="video-action-error" role="alert">
          {deleteError}
          <button type="button" style={{ marginLeft: 10 }} onClick={() => setDeleteError('')}>Dismiss</button>
        </div>
      )}

      <SectionHeader eyebrow="PROCESSED CLIPS" title={`Your Video Library (${videos.length})`} />

      {!loadError && videos.length === 0 ? (
        <EmptyState title="No videos yet" text="Drop a cricket match clip above to begin shot classification and player tracking." />
      ) : (
        <div style={{ display: 'grid', gap: 14 }}>
          {videos.map((v) => (
            <GlassCard key={v.id}>
              <div style={{ display: 'grid', gridTemplateColumns: 'minmax(180px, 230px) minmax(0, 1fr)', gap: 18, alignItems: 'center' }} className="video-row-responsive">
                <Link to={`/videos/${v.id}`} style={{ display: 'block', borderRadius: 10, overflow: 'hidden', aspectRatio: '16/9', background: 'var(--bg-secondary)', border: '1px solid var(--border-subtle)' }}>
                  {v.frame_urls?.length > 0 ? (
                    <img src={v.frame_urls[0]} alt={`Frame from ${v.filename || 'video'}`} style={{ width: '100%', height: '100%', objectFit: 'cover', display: 'block' }} />
                  ) : (
                    <div style={{ height: '100%', display: 'grid', placeItems: 'center', fontSize: '0.82rem' }} className="muted">
                      {v.status === 'completed' ? 'No kept frames' : STATUS_LABEL[v.status] || v.status}
                    </div>
                  )}
                </Link>

                <div style={{ display: 'grid', gap: 10, minWidth: 0 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 10, flexWrap: 'wrap' }}>
                    <div style={{ minWidth: 0 }}>
                      <Link to={`/videos/${v.id}`} style={{ fontSize: '1.1rem', fontWeight: 700, color: 'var(--text-primary)', overflowWrap: 'anywhere' }}>
                        {v.filename || v.id}
                      </Link>
                      <div className="muted" style={{ fontSize: '0.78rem' }}>
                        {v.created_at ? new Date(v.created_at).toLocaleString() : 'Upload time unavailable'}
                      </div>
                    </div>
                    <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                      <span className={`video-status video-status--${v.status}`}>{STATUS_LABEL[v.status] || v.status}</span>
                      {v.tracking?.status && (
                        <Badge tone={v.tracking.status === 'completed' ? 'green' : v.tracking.status === 'failed' ? 'red' : 'gold'}>
                          CV Tracking: {v.tracking.status}
                        </Badge>
                      )}
                      {v.filter_bypassed && <span className="filter-bypass-badge">Filter bypassed</span>}
                    </div>
                  </div>

                  {v.status === 'failed' && <div className="error">{v.error || 'Processing failed.'}</div>}
                  {v.warning && <div className="video-warning">{v.warning}</div>}

                  {v.status === 'completed' && (
                    <dl className="video-metadata">
                      <div><dt>Duration</dt><dd>{fmtDuration(v.duration_s)}</dd></div>
                      <div><dt>Resolution</dt><dd>{v.width && v.height ? `${v.width} × ${v.height}` : '—'}</dd></div>
                      <div><dt>Frame rate</dt><dd>{v.fps ? `${Math.round(v.fps)} fps` : '—'}</dd></div>
                      <div><dt>Frames kept / rej</dt><dd>{v.kept_frame_count ?? 0} / {v.rejected_frame_count ?? 0}</dd></div>
                      <div><dt>Main camera</dt><dd>{v.filter_bypassed ? 'Bypassed' : `${Number(v.main_camera_percent || 0).toFixed(1)}%`}</dd></div>
                    </dl>
                  )}

                  <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
                    <Link className="gradient-button gradient-button--small" to={`/videos/${v.id}`}>
                      <Play size={14} aria-hidden="true" />
                      Open CV Workspace
                    </Link>
                    <button
                      type="button"
                      className="video-delete-button"
                      disabled={deleteBusyId !== null}
                      onClick={() => deleteVideo(v)}
                    >
                      <Trash2 size={14} style={{ marginRight: 5, verticalAlign: 'middle' }} />
                      {deleteBusyId === v.id ? 'Deleting…' : 'Delete'}
                    </button>
                  </div>
                </div>
              </div>
            </GlassCard>
          ))}
        </div>
      )}
    </div>
  )
}
