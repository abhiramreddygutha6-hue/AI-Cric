import { downloadCsv } from '../services/csv.js'

export default function ExportCsv({ filename, headers, rows }) {
  return (
    <p className="export">
      <button onClick={() => downloadCsv(filename, headers, rows)}>Export CSV</button>
    </p>
  )
}
