export const PHASES = ['powerplay', 'middle', 'death', 'other']

// Seasons offered in dropdowns (newest first)
const THIS_YEAR = new Date().getFullYear()
export const SEASONS = Array.from({ length: THIS_YEAR - 2007 }, (_, i) => THIS_YEAR - i)

export function fmt(value, digits = 2) {
  if (value === null || value === undefined) return '–'
  return typeof value === 'number' && !Number.isInteger(value) ? value.toFixed(digits) : String(value)
}

export function pct(value) {
  return value === null || value === undefined ? '–' : `${Number(value).toFixed(1)}%`
}

// [2019, 2020, 2021, 2023] -> "2019-2021, 2023"
export function yearRanges(years) {
  const out = []
  let start = null
  let prev = null
  for (const y of years || []) {
    if (start === null) start = prev = y
    else if (y === prev + 1) prev = y
    else { out.push(start === prev ? `${start}` : `${start}-${prev}`); start = prev = y }
  }
  if (start !== null) out.push(start === prev ? `${start}` : `${start}-${prev}`)
  return out.join(', ')
}
