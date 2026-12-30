import { Link } from 'react-router-dom'
import { SITE } from '../site.js'

export default function Footer() {
  const who = [SITE.team.join(', '), SITE.course, SITE.college].filter(Boolean)
  return <footer>
    <div className="in">
      <div>
        <p className="name">StoneSink</p>
        <p>Ten-year carbon removal forecasts from a few years of measurements.</p>
        {who.map(t => <p key={t}>{t}</p>)}
      </div>
      <nav aria-label="Footer">
        <Link to="/">Home</Link><Link to="/forecast">Forecast</Link><Link to="/about">About</Link>
        <a href={SITE.github}>GitHub</a>
      </nav>
      <p className="limit">Trained on simulated farms only. Not advice for real fields.</p>
    </div>
  </footer>
}
