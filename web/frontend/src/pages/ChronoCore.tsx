import { lazy, Suspense, useEffect, useState } from 'react'
import Guard from '../components/Guard'
import { hasWebGL } from '../webgl'
import { useApp } from '../App'
import { fmt, hex, load as loadJson } from '../lib'
const Chrono3D = lazy(() => import('../components/Chrono3D'))

// A browser copy of harness/cc_model.py (the model the QEMU device was checked against).
// It is labelled DERIVED everywhere: it is not the QEMU device.
const M64 = (1n << 64n) - 1n
type St = 'IDLE' | 'ARMED' | 'DONE'
interface Ch { state: St; staged: boolean; duration: bigint; deadline: bigint; expiry: bigint }
interface Dev { counter: bigint; last: number; ch: Ch[]; log: string[] }
const fresh = (): Dev => ({ counter: 0n, last: 0, ch: [0, 1].map(() => ({ state: 'IDLE' as St, staged: false, duration: 0n, deadline: 0n, expiry: 0n })), log: [] })
const RESULT = ['0 ok', '1 bad mask', '2 busy', '3 missing duration']
const status = (d: Dev) => d.ch.reduce((b, c, i) => b | (+(c.state === 'ARMED') << i) | (+(c.state === 'DONE') << (2 + i)) | (+c.staged << (4 + i)), 0) | (d.last << 8)
const h64 = (v: bigint) => { const s = v.toString(16).toUpperCase().padStart(16, '0'); return `0x${s.slice(0, 8)}_${s.slice(8)}` }

function commit(d: Dev, mask: number): Dev {
  const n = structuredClone(d) as Dev
  const chosen = [0, 1].filter(i => (mask >> i) & 1)
  const code = ![1, 2, 3].includes(mask) ? 1 : chosen.some(i => n.ch[i].state !== 'IDLE') ? 2 : chosen.some(i => !n.ch[i].staged) ? 3 : 0
  n.last = code
  n.log.unshift(`COMMIT ${mask} → result ${RESULT[code]}`)
  if (code) return n
  for (const i of chosen) {
    const c = n.ch[i]; c.staged = false; c.deadline = (n.counter + c.duration) & M64
    if (c.duration === 0n) { c.state = 'DONE'; c.expiry = n.counter } else c.state = 'ARMED'
  }
  return n
}
function step(d: Dev, k: bigint): Dev {
  const n = structuredClone(d) as Dev
  for (const c of n.ch) if (c.state === 'ARMED') { const dist = (c.deadline - n.counter) & M64; if (dist >= 1n && dist <= k) { c.state = 'DONE'; c.expiry = c.deadline } }
  n.counter = (n.counter + k) & M64
  n.log.unshift(`STEP ${k} → counter ${h64(n.counter)}`)
  return n
}

const REGS: [string, string, string, string][] = [
  ['0x00', 'ID', 'RO', '0x31524843 ("CHR1")'], ['0x04', 'STATUS', 'RO', '[1:0] armed, [3:2] done, [5:4] staged, [9:8] last COMMIT result'],
  ['0x08', 'COMMIT', 'WO', 'channel mask 1, 2 or 3: arm the selected channels together'], ['0x0C', 'ACK', 'WO', 'write 1 to bit n: channel n DONE → IDLE'],
  ['0x10', 'SNAP', 'WO', 'copy the 64-bit counter into the snapshot latch'], ['0x14 / 0x18', 'SNAP_LO / HI', 'RO', 'snapshot, bits 31..0 / 63..32'],
  ['0x20', 'DELAY0', 'WO', 'channel 0 duration in ticks (marks it staged)'], ['0x24 / 0x28', 'DONE0_LO / HI', 'RO', 'channel 0 expiry tick'],
  ['0x30', 'DELAY1', 'WO', 'channel 1 duration'], ['0x34 / 0x38', 'DONE1_LO / HI', 'RO', 'channel 1 expiry tick'],
  ['0x40 / 0x44', 'SEED_LO / HI', 'RW', 'test only: value to load'], ['0x48', 'LOAD', 'WO', 'test only: counter = SEED'], ['0x4C', 'STEP', 'WO', 'test only: advance the counter n ticks']
]

export default function ChronoCore() {
  const app = useApp()
  const [cc, setCc] = useState<any>(null)
  const [d, setD] = useState<Dev>(() => ({ ...fresh(), counter: 0xFFFFFF00n }))
  const [dl, setDl] = useState(['500', '500'])
  const [stepN, setStepN] = useState('100')
  useEffect(() => { loadJson('chronocore').then(setCc) }, [])
  const [rk, setRk] = useState(0)
  const rings = d.ch.map(c => ({ state: c.state, progress: c.state === 'DONE' ? 1 : c.state === 'ARMED' && c.duration > 0n ? 1 - Number((c.deadline - d.counter) & M64) / Number(c.duration) : 0 }))
  const irq = d.ch.some(c => c.state === 'DONE')
  const st = status(d)
  const stage = (i: number) => { const v = BigInt(dl[i] || '0'); setD(x => { const n = structuredClone(x) as Dev; n.ch[i].duration = v & 0xFFFFFFFFn; n.ch[i].staged = true; n.log.unshift(`DELAY${i} ← ${v}`); return n }) }
  const ack = (m: number) => setD(x => { const n = structuredClone(x) as Dev; n.ch.forEach((c, i) => { if ((m >> i) & 1 && c.state === 'DONE') c.state = 'IDLE' }); n.log.unshift(`ACK ${m}`); return n })
  const diff = cc?.diff

  return <div className="page">
    <div className="g g46 hero"><div>
    <div className="kicker">ChronoCore / virtual QEMU peripheral</div>
    <h1 className="big" style={{ fontSize: 'clamp(44px,4.4vw,66px)' }}>{'Ask for a duration.\nNever build a deadline.'}</h1>
    <p className="lead">A timer peripheral we designed and modelled in C inside QEMU, at 0x40030000 on IRQ 31. Firmware writes how long to wait; the device keeps a 64-bit counter and stores the exact expiry tick.</p></div>
      {hasWebGL && <Guard name="3D view" fallback={null}><div className="stage mini"><Suspense fallback={null}><Chrono3D ch={rings} irq={irq} resetKey={rk} /></Suspense><div className="stage-tl"><button className="segbtn" onClick={() => setRk(k => k + 1)}>Reset camera</button></div><div className="stage-ui"><span className="src CONCEPTUAL">CONCEPTUAL</span> follows the panel below</div></div></Guard>}
    </div>

    <div className="g g115">
      <section className="card" aria-label="Try the specification model" data-tour="try">
        <div className="row" style={{ justifyContent: 'space-between' }}><h3 style={{ margin: 0 }}>Try it</h3><span className="src DERIVED">DERIVED · spec model in your browser, not the QEMU device</span></div>
        <div className="mono" style={{ fontSize: 26, color: 'var(--cyan)', margin: '14px 0 4px' }}>{h64(d.counter)}</div>
        <div className="muted" style={{ fontSize: 13, marginBottom: 12 }}>64-bit counter · the low word carries into the high word</div>
        <div className="row" style={{ gap: 10, flexWrap: 'wrap' }}>
          {[0, 1].map(i => <div key={i} className="row" style={{ gap: 6 }}>
            <label className="mono" htmlFor={`d${i}`} style={{ fontSize: 13 }}>DELAY{i}</label>
            <input id={`d${i}`} className="small-in" style={{ width: 90 }} value={dl[i]} onChange={e => setDl(v => v.map((x, j) => j === i ? e.target.value.replace(/\D/g, '') : x))} />
            <button className="btn-o" onClick={() => stage(i)}>write</button>
          </div>)}
        </div>
        <div className="row" style={{ gap: 8, margin: '12px 0', flexWrap: 'wrap' }}>
          <span className="mono" style={{ fontSize: 13 }}>COMMIT</span>
          {[1, 2, 3, 0, 4].map(m => <button key={m} className="btn-o" onClick={() => setD(x => commit(x, m))}>{m}{m === 0 || m === 4 ? ' (bad)' : ''}</button>)}
        </div>
        <div className="row" style={{ gap: 8, flexWrap: 'wrap' }}>
          <span className="mono" style={{ fontSize: 13 }}>STEP</span>
          <input className="small-in" style={{ width: 110 }} value={stepN} onChange={e => setStepN(e.target.value.replace(/\D/g, ''))} aria-label="Ticks to step" />
          <button className="btn-o" onClick={() => setD(x => step(x, BigInt(stepN || '0')))}>step</button>
          <button className="btn-o" onClick={() => ack(3)}>ACK 3</button>
          <button className="btn-o" onClick={() => setD(x => ({ ...x, counter: 0xFFFFFF00n, log: ['LOAD 0x00000000_FFFFFF00', ...x.log] }))}>LOAD 0xFFFFFF00</button>
          <button className="link" onClick={() => setD({ ...fresh(), counter: 0xFFFFFF00n })}>reset</button>
        </div>
        <table className="t" style={{ marginTop: 14 }}>
          <thead><tr><th>Channel</th><th>State</th><th>Staged</th><th>Deadline / expiry</th></tr></thead>
          <tbody>{d.ch.map((c, i) => <tr key={i}><td className="mono">ch{i}</td>
            <td className="mono" style={{ color: c.state === 'DONE' ? 'var(--amber)' : c.state === 'ARMED' ? 'var(--cyan)' : 'var(--titanium)' }}>{c.state}</td>
            <td className="mono">{c.staged ? `yes (${c.duration})` : 'no'}</td>
            <td className="mono">{c.state === 'DONE' ? h64(c.expiry) : c.state === 'ARMED' ? h64(c.deadline) : '—'}</td></tr>)}</tbody>
        </table>
        <div className="row" style={{ gap: 18, marginTop: 12, flexWrap: 'wrap' }} aria-live="polite">
          <span className="mono">STATUS {hex(BigInt(st), 32)}</span>
          <span className="mono">last COMMIT: <b style={{ color: d.last ? 'var(--coral)' : 'var(--mint)' }}>{RESULT[d.last]}</b></span>
          <span className="mono">IRQ 31: <b style={{ color: irq ? 'var(--amber)' : 'var(--titanium)' }}>{irq ? 'asserted' : 'low'}</b></span>
        </div>
        <div className="mono muted" style={{ fontSize: 12, marginTop: 10, maxHeight: 110, overflow: 'auto' }}>{d.log.slice(0, 8).map((l, i) => <div key={i}>{l}</div>)}</div>
        <p className="muted" style={{ fontSize: 13 }}>Try: write both delays, COMMIT 3, then step 100 five times. Both channels expire at 0x00000001_000000F4, across the 32-bit wrap. Then COMMIT 3 again without ACK: result 2 busy.</p>
      </section>

      <section>
        <div className="card" data-tour="recorded">
          <h3>Recorded on the patched QEMU <span className="src RECORDED">RECORDED</span></h3>
          {diff && <div className="stats" style={{ marginBottom: 10 }}>
            <div className="stat"><div className="n">{fmt(diff.total_ops)}</div><div className="l">random register operations</div></div>
            <div className="stat"><div className="n">{fmt(diff.total_reads_compared)}</div><div className="l">reads compared with the model</div></div>
            <div className="stat"><div className="n" style={{ color: 'var(--mint)' }}>{diff.mismatches}</div><div className="l">mismatches</div></div>
            {cc.acceptance && <div className="stat"><div className="n">{cc.acceptance.passed}/{cc.acceptance.total}</div><div className="l">P6 acceptance checks</div></div>}
          </div>}
          {diff && <p className="muted" style={{ fontSize: 13 }}>Coverage: {Object.entries(diff.coverage).map(([k, v]) => `${k} ${fmt(v as number)}`).join(' · ')}</p>}
          <h3 style={{ marginTop: 14 }}>Gate 2: two 500-tick timers across the 32-bit wrap</h3>
          <pre className="mono" style={{ fontSize: 12.5, color: 'var(--ivory2)', margin: 0, whiteSpace: 'pre-wrap' }}>{cc?.gate2?.join('\n')}</pre>
          <div className="row" style={{ gap: 18, marginTop: 10 }}>
            {cc && <button className="link" onClick={() => app.openFile(cc.p6_file, 'P6 acceptance log')}>Acceptance log ↗</button>}
            {cc && <button className="link" onClick={() => app.openFile(cc.diff_file, 'Differential test result')}>Differential result ↗</button>}
          </div>
        </div>
        <p className="muted" style={{ fontSize: 13, marginTop: 12 }}>Live ChronoCore runs need the patched QEMU (tools/build_qemu.sh). A 64-bit counter can also wrap: at 1 GHz after about 584 years. ChronoCore removes the application’s own deadline arithmetic; it does not make wrapping impossible.</p>
      </section>
    </div>

    <section className="card" style={{ marginTop: 24 }}>
      <h3>Register map (from qemu/chronocore.c)</h3>
      <table className="t"><thead><tr><th>Offset</th><th>Name</th><th></th><th>Meaning</th></tr></thead>
        <tbody>{REGS.map(r => <tr key={r[1]}><td className="mono">{r[0]}</td><td className="mono">{r[1]}</td><td className="mono muted">{r[2]}</td><td>{r[3]}</td></tr>)}</tbody></table>
    </section>
  </div>
}
