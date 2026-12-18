export default function Status({ loading, error }) {
  if (loading) {
    return (
      <div className="skeleton" role="status" aria-busy="true" aria-label="Loading">
        <span /><span /><span />
      </div>
    )
  }
  if (error) return <p className="error">Error: {error}</p>
  return null
}
