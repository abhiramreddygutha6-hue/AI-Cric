// cells[row][col] = { text, sub, score (0 to 1, higher is greener, or null), title }
export default function Heatmap({ rows, cols, cells, corner = '' }) {
  return (
    <div className="table-wrap">
      <table className="heat">
        <thead>
          <tr><th>{corner}</th>{cols.map((c, j) => <th key={j}>{c}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <th>{r}</th>
              {cols.map((c, j) => {
                const cell = cells[i][j] || {}
                const s = cell.score
                return (
                  <td key={j} title={cell.title || ''} className={s == null ? 'heat-empty' : ''}
                      style={s == null ? undefined : { background: `color-mix(in srgb, var(--green) ${Math.round(s * 75)}%, transparent)` }}>
                    <div>{cell.text ?? '–'}</div>
                    {cell.sub && <small>{cell.sub}</small>}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
