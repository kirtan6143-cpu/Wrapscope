import { useEffect, useState } from 'react'
import { Page, useApp } from '../App'

interface Step { page: Page; at?: string; title: string; text: string; short?: boolean }
// The tour only points at things. It never presses Run or changes an input by itself.
const STEPS: Step[] = [
  { page: 'experiment', at: 'headline', short: true, title: 'The problem', text: 'The firmware was asked to wait 500 ticks. It said “done” after 0. A car odometer rolling from 999999 back to 000000 causes the same kind of confusion.' },
  { page: 'experiment', at: 'register', title: 'Why it happens', text: 'Start + 500 needs 33 bits, but the register holds 32. The extra bit falls off, the stored deadline becomes 0, and the start value already looks “past” it.' },
  { page: 'experiment', at: 'start', short: true, title: 'Your turn: one tick', text: 'Press −1, then Run on QEMU. The same code now waits all 500 ticks. Or type any start value you like.' },
  { page: 'experiment', at: 'timing', short: true, title: 'Who decides?', text: 'The top bar is what the firmware did. The oracle bar comes from the specification alone; the oracle never sees the firmware.' },
  { page: 'experiment', at: 'board', title: 'What is running', text: 'A teaching model of the emulated system. Click a part to see what it does. Close the chip, rotate it, or switch to the 2D signal path.' },
  { page: 'campaign', at: 'heat', short: true, title: '3,586 cases', text: 'Red cells contain failures. Click one, then click a case: it opens in the Experiment page with the same inputs.' },
  { page: 'campaign', at: 'zoom', title: 'Why random testing misses it', text: 'For this case only 500 of about 4.3 billion start values fail. WrapScope goes straight to the rollover instead of hoping to land there.' },
  { page: 'campaign', at: 'tools', title: 'Other tools, fairly', text: 'CBMC finds all six C faults when given our property, and we say so. WrapScope adds the compiled ARM code actually running.' },
  { page: 'wrapfix', at: 'bits', short: true, title: 'Eleven bits', text: 'Raised amber bits are the ones WrapFix changed in the compiled program. Switch between Original and Repaired.' },
  { page: 'wrapfix', at: 'retest', title: 'Tested again', text: 'The same campaign on the repaired program: this routine goes from 76 failures to 0, and the other 13 routines behave exactly as before.' },
  { page: 'chronocore', at: 'try', short: true, title: 'Prevent it in hardware', text: 'Write both delays, press COMMIT 3, then step. The firmware gives a duration and never computes a deadline. This panel is a browser copy of the specification model.' },
  { page: 'chronocore', at: 'recorded', title: 'Checked on QEMU', text: '101,051 random operations on the QEMU device were compared with an independent model, with no mismatch.' },
  { page: 'evidence', at: 'story', short: true, title: 'Does this happen in real code?', text: 'TinyUSB’s first fix still failed 23 of our cases; its final fix passed them all. We reproduced this history; we did not discover it.' },
  { page: 'limits', at: 'limits', short: true, title: 'What we do not claim', text: 'An emulator, planted faults and one repair pattern. Knowing where the evidence stops is part of the work.' }
]
export default function Tour({ short, onExit, onLength }: { short: boolean; onExit: () => void; onLength: (s: boolean) => void }) {
  const app = useApp()
  const steps = short ? STEPS.filter(s => s.short) : STEPS
  const [i, setI] = useState(0)
  const [right, setRight] = useState(true)
  const s = steps[Math.min(i, steps.length - 1)]
  useEffect(() => { setI(0) }, [short])
  useEffect(() => {
    app.go(s.page)
    let el: Element | null = null, tries = 0, t = 0
    const find = () => {
      el = document.querySelector(`[data-tour="${s.at}"]`)
      if (el) { const b = el.getBoundingClientRect(); setRight(b.left + b.width / 2 < innerWidth / 2 + 40); el.classList.add('tour-on'); el.scrollIntoView({ block: 'center', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' }) }
      else if (tries++ < 40) t = window.setTimeout(find, 100)
    }
    t = window.setTimeout(find, 60)
    return () => { clearTimeout(t); el?.classList.remove('tour-on') }
  }, [s])
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === 'Escape' && onExit(); addEventListener('keydown', k); return () => removeEventListener('keydown', k) }, [onExit])
  return <aside className={'tour' + (right ? ' r' : '')} role="region" aria-label="Guided tour">
    <div className="row" style={{ justifyContent: 'space-between' }}>
      <div className="seg" role="group" aria-label="Tour length"><button aria-pressed={short} onClick={() => onLength(true)}>3 min</button><button aria-pressed={!short} onClick={() => onLength(false)}>10 min</button></div>
      <span className="mono muted" style={{ fontSize: 13 }}>{i + 1} of {steps.length}</span>
    </div>
    <div aria-live="polite"><h3 style={{ margin: '12px 0 4px' }}>{s.title}</h3><p style={{ margin: 0, fontSize: 15 }}>{s.text}</p></div>
    <div className="tour-bar"><i style={{ width: `${(i + 1) / steps.length * 100}%` }} /></div>
    <div className="row" style={{ gap: 8 }}>
      <button className="btn-o" onClick={() => setI(x => Math.max(0, x - 1))} aria-disabled={i === 0} style={{ opacity: i ? 1 : .45 }}>Back</button>
      {i < steps.length - 1 ? <button className="btn-a" onClick={() => setI(x => x + 1)}>Next</button> : <button className="btn-a" onClick={onExit}>Finish</button>}
      <button className="link" style={{ marginLeft: 'auto', fontSize: 14 }} onClick={() => setI(0)}>Restart</button><button className="link" style={{ fontSize: 14 }} onClick={onExit}>Exit</button>
    </div>
  </aside>
}
