import { useEffect, useState } from 'react'
import { api } from './api.js'

// Player photos, loaded once and shared: { "Virat Kohli": { url, credit } }
let cached = null
let pending = null

export function usePhotos() {
  const [photos, setPhotos] = useState(cached || {})
  useEffect(() => {
    if (cached) return undefined
    let live = true
    pending = pending || api.get('/directory/players').then((r) => (cached = r.photos || {})).catch(() => (cached = {}))
    pending.then((p) => live && setPhotos(p))
    return () => { live = false }
  }, [])
  return photos
}
