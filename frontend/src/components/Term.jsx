import { GLOSSARY } from '../services/glossary.js'

export default function Term({ label }) {
  const def = GLOSSARY[String(label).toLowerCase()]
  return def ? <span className="term" title={def}>{label}</span> : <>{label}</>
}
