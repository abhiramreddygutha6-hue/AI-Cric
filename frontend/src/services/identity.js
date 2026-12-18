// Team and player visual identity: a slug for image files, initials, and a stable colour per name.
export const slug = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '')

export function initials(name, max = 2) {
  const w = name.split(/\s+/).filter(Boolean)
  if (w.length === 0) return '?'
  if (w.length === 1) return w[0].slice(0, max).toUpperCase()
  if (max >= 3) return w.slice(0, 3).map((x) => x[0]).join('').toUpperCase()
  return (w[0][0] + w[w.length - 1][0]).toUpperCase()
}

export function colorFor(name) {
  let h = 0
  for (const c of name) h = (h * 31 + c.charCodeAt(0)) % 360
  return `hsl(${h} 42% 30%)`
}
