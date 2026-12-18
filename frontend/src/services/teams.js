import { colorFor, initials } from './identity.js'

// Approximate brand colours and short codes (not official logos). Older and newer franchise names share one emblem.
export const FRANCHISES = [
  { code: 'MI', c1: '#004BA0', c2: '#D1AB3E', names: ['Mumbai Indians'] },
  { code: 'CSK', c1: '#F9CD05', c2: '#0B4EA2', names: ['Chennai Super Kings'] },
  { code: 'RCB', c1: '#C8102E', c2: '#E8B923', names: ['Royal Challengers Bangalore', 'Royal Challengers Bengaluru'] },
  { code: 'KKR', c1: '#3A225D', c2: '#D4AF37', names: ['Kolkata Knight Riders'] },
  { code: 'SRH', c1: '#F26522', c2: '#1B1B1B', names: ['Sunrisers Hyderabad'] },
  { code: 'DC', c1: '#17449B', c2: '#EF1B23', names: ['Delhi Capitals', 'Delhi Daredevils'] },
  { code: 'PBKS', c1: '#D71920', c2: '#C0C0C0', names: ['Punjab Kings', 'Kings XI Punjab'] },
  { code: 'RR', c1: '#EA1A85', c2: '#254AA5', names: ['Rajasthan Royals'] },
  { code: 'LSG', c1: '#1BA1E2', c2: '#F57C00', names: ['Lucknow Super Giants'] },
  { code: 'GT', c1: '#1C2E4A', c2: '#B08D57', names: ['Gujarat Titans'] },
  { code: 'GL', c1: '#F26B21', c2: '#1B1B1B', names: ['Gujarat Lions'] },
  { code: 'DCH', c1: '#1F3A93', c2: '#D9A441', names: ['Deccan Chargers'] },
  { code: 'PWI', c1: '#2BB5E8', c2: '#1B1B1B', names: ['Pune Warriors', 'Pune Warriors India'] },
  { code: 'RPS', c1: '#6C2F8F', c2: '#E7A33B', names: ['Rising Pune Supergiant', 'Rising Pune Supergiants'] },
  { code: 'KTK', c1: '#F58220', c2: '#5B2A86', names: ['Kochi Tuskers Kerala'] },
]

export function teamStyle(name) {
  const n = (name || '').toLowerCase()
  const f = FRANCHISES.find((x) => x.names.some((t) => t.toLowerCase() === n))
  return f || { code: initials(name || '?', 3), c1: colorFor(name || '?'), c2: '#f1f3ee' }
}

// Dark or light text, whichever reads better on a colour.
export function textOn(hex) {
  const h = hex.startsWith('#') ? hex : '#1b1b1b'
  const c = [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
  return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2] > 0.45 ? '#10201a' : '#ffffff'
}

// The ten teams listed on the IPL website, and the franchises that no longer play.
export const CURRENT_IPL = [
  'Chennai Super Kings', 'Delhi Capitals', 'Gujarat Titans', 'Kolkata Knight Riders', 'Lucknow Super Giants',
  'Mumbai Indians', 'Punjab Kings', 'Rajasthan Royals', 'Royal Challengers Bengaluru', 'Sunrisers Hyderabad',
]
export const FORMER_IPL = ['Deccan Chargers', 'Gujarat Lions', 'Kochi Tuskers Kerala', 'Pune Warriors India', 'Rising Pune Supergiant']
