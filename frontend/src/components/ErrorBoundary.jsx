import React from 'react'

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props)
    this.state = { error: null }
  }

  static getDerivedStateFromError(error) {
    return { error }
  }

  componentDidCatch(error, info) {
    console.error('AiCric render error', error, info)
  }

  render() {
    if (this.state.error) {
      return (
        <main className="container">
          <div className="error-state" role="alert">
            <strong>AiCric hit a display error</strong>
            <p>Reload the page or return to the dashboard. Your stored data was not changed.</p>
            <button type="button" className="gradient-button" onClick={() => window.location.assign('/')}>Return home</button>
          </div>
        </main>
      )
    }
    return this.props.children
  }
}
