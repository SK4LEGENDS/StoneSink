import { Component } from 'react'
import { settled } from '../lib/usePageTurn.js'

/** Holds a 3D scene until a page change has finished, and keeps the page working when the scene cannot start,
 *  for example without WebGL. `wait` is shown in the meantime. */
export default class Quiet extends Component {
  state = { failed: false, go: false }
  static getDerivedStateFromError() { return { failed: true } }
  componentDidMount() { this.here = true; settled().then(() => this.here && this.setState({ go: true })) }
  componentWillUnmount() { this.here = false }
  componentDidCatch() { this.props.onFail?.() }
  render() { return this.state.failed ? null : this.state.go ? this.props.children : this.props.wait ?? null }
}
