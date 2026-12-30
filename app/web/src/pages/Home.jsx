import { useState } from 'react'
import { Link } from 'react-router-dom'
import FanChart from '../components/FanChart.jsx'
import YearSlider from '../components/YearSlider.jsx'
import { fmt } from '../lib/format.js'
import hero from '../hero.json'

export default function Home() {
  const [used, setUsed] = useState(3), [lo, , , , hi] = hero.years[used].late
  return <>
    <section className="hero"><div className="in">
      <div className="pitch">
        <h1>Forecast ten years of carbon removal from a few years of measurements</h1>
        <p className="lead">Crushed rock spread on farmland slowly removes CO₂. StoneSink reads early water samples from a field and draws 200 possible futures.</p>
        <Link className="btn go big" to="/forecast">Try the forecast</Link>
      </div>
      <div className="demo">
        <YearSlider years={hero.years} used={used} onChange={setUsed} />
        <FanChart years={hero.years} used={used} truth={hero.truth} weeks={hero.weeks} fixed="measured" height={360} label={hero.model.target === 'net' ? 'Net removal' : 'Carbon export'} />
        <p className="note" aria-live="polite">One simulated farm. Likely range for years 6 to 10: <b>{fmt(lo)} to {fmt(hi)} t CO₂/ha</b>.{hero.truth && ' The dark line is what the simulator produced.'}</p>
      </div>
    </div></section>

    <section className="band"><div className="in problem">
      <div><h2>Ten years is a long time to measure a field</h2>
        <p>The rock keeps working for years, and every visit and lab test costs money. If a short record can predict the rest, projects can stop measuring sooner. StoneSink tests how short that record can be.</p></div>
      <div className="decade" role="img" aria-label="Ten years: the first few are measured, the rest are forecast">
        {Array.from({ length: 10 }, (_, i) => <i key={i} className={i < 3 ? 'on' : ''}>{i + 1}</i>)}
        <span>Measured</span><span>Forecast</span></div>
    </div></section>

    <section className="block"><div className="in">
      <h2>How to get a forecast</h2>
      <ol className="steps">
        <li><h3>Enter a farm</h3><p>Rock dose, climate, water samples and weather. Type them, paste from Excel or upload a CSV. Three example farms are ready to use.</p></li>
        <li><h3>Draw the futures</h3><p>The model generates 200 different ten-year paths that could follow from your measurements. It takes a few seconds.</p></li>
        <li><h3>Read the range</h3><p>If the futures agree, the range is narrow. Move the slider to see how each extra year of measuring changes it.</p></li>
      </ol>
    </div></section>

    <section className="close"><div className="in">
      <h2>See what a few years of samples can tell you</h2>
      <div className="row"><Link className="btn go big" to="/forecast">Try the forecast</Link><Link to="/about">Read about the project</Link></div>
    </div></section>
  </>
}
