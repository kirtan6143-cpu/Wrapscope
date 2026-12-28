import { Component, ReactNode } from 'react'
// If one page or 3D view fails, the rest of the site keeps working and says what happened.
export default class Guard extends Component<{ children: ReactNode; fallback?: ReactNode; name: string }, { err: string }> {
  state = { err: '' }
  static getDerivedStateFromError(e: Error) { return { err: e.message || 'unknown error' } }
  render() {
    if (!this.state.err) return this.props.children
    return this.props.fallback ?? <div className="page"><h2>This page hit a problem</h2><p className="dim">{this.props.name}: {this.state.err}</p><button className="btn-a" onClick={() => this.setState({ err: '' })}>Try again</button></div>
  }
}
