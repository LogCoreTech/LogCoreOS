import { Component } from 'react'
import { TriangleAlert } from 'lucide-react'

export default class ErrorBoundary extends Component {
  constructor(props) {
    super(props)
    this.state = { hasError: false, error: null }
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error }
  }

  componentDidCatch(error, info) {
    // Loud, findable log — open DevTools console to get the real message + stack
    // (the on-screen message is minified). Keep this when diagnosing crashes.
    console.error('Unhandled render error:', error?.message, error, info.componentStack)
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="h-full overflow-y-auto bg-page" data-testid="scroll-screen">
        <div className="min-h-full flex items-center justify-center p-4">
          <div className="card p-6 max-w-sm w-full text-center">
            <TriangleAlert className="w-8 h-8 mx-auto mb-3 text-orange-500" strokeWidth={1.75} aria-hidden="true" />
            <h2 className="font-display font-semibold text-lg mb-2">Something went wrong</h2>
            <p className="text-sm text-charcoal-500 dark:text-charcoal-400 mb-4">
              {this.state.error?.message || 'An unexpected error occurred.'}
            </p>
            <div className="flex gap-2 justify-center flex-wrap">
              <button onClick={() => window.location.reload()} className="btn-ghost">
                Reload
              </button>
              <button
                onClick={() => { this.setState({ hasError: false, error: null }); window.location.href = '/' }}
                className="btn-primary"
              >
                Go Home
              </button>
            </div>
          </div>
        </div>
        </div>
      )
    }
    return this.props.children
  }
}
