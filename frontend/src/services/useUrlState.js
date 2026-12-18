import { useSearchParams } from 'react-router-dom'

// Keeps filter values in the web address (?phase=death&season=2023), so a view can be bookmarked or shared.
// Values are strings; a value equal to its default is left out of the address.
export function useUrlState(defaults) {
  const [params, setParams] = useSearchParams()
  const values = {}
  for (const k of Object.keys(defaults)) values[k] = params.has(k) ? params.get(k) : String(defaults[k])
  const set = (patch) => {
    const next = new URLSearchParams(params)
    for (const [k, v] of Object.entries(patch)) {
      if (v === '' || v === null || v === undefined || String(v) === String(defaults[k])) next.delete(k)
      else next.set(k, String(v))
    }
    setParams(next, { replace: true })
  }
  return [values, set]
}
