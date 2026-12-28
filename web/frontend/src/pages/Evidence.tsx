import { useEffect, useMemo, useState } from 'react'
import { useApp } from '../App'
import { fmt, isFail, load, REAL_TITLE, Run } from '../lib'
import { ToolTable } from './Campaign'

const STORY: [string, string, string][] = [
  ['TinyUSB delay', 'tinyusb_delay_2019,tinyusb_delay_fix1,tinyusb_delay_fix2', 'The first fix still failed; the second one passed everything.'],
  ['Arduino Renesas core · Wire timeout', 'renesas_wire_2023,renesas_wire_fixed', 'Fix 8c7071f (issue #195).'],
  ['Marlin', 'marlin_elapsed_when,marlin_elapsed_interval', 'All 2-argument failures need timeouts of 2^31 ticks or more. That may be outside what Marlin intends to support, so we do not call it a Marlin bug.']
]

export default function Evidence() {
  const app = useApp()
  const [rw, setRw] = useState<Run | null>(null)
  const [idx, setIdx] = useState<any>(null)
  const [cmp, setCmp] = useState<any>({})
  const [q, setQ] = useState('')
  useEffect(() => { load<Run>('run_realworld').then(setRw); load('index').then(setIdx); load('comparisons').then(setCmp) }, [])
  const fails = useMemo(() => {
    const m: Record<string, { f: number; n: number; first?: any }> = {}
    for (const r of rw?.records ?? []) { const x = m[r.routine] ??= { f: 0, n: 0 }; x.n++; if (isFail(r.v)) { x.f++; x.first ??= r } }
    return m
  }, [rw])

  const files: [string, string][] = idx ? [
    ...Object.values(idx).flatMap((r: any) => (r.files ?? [r.file]).map((f: string) => [f, r.label] as [string, string])),
    ['evidence-p4-wrapscope-patched-20261209-225221.report.json', 'WrapFix patch report'], ['evidence-p6-cc-diff-20261209-225339.json', 'ChronoCore differential test'],
    ['evidence-p6-20261209-225351.txt', 'P6 acceptance (ChronoCore)'], ['realworld.c', 'Real-world routines, ported verbatim with source links'],
    ['summary.txt', 'Static analysis summary'], ['random_start.out.json', 'Random-start analysis'], ['oracle_bruteforce.out.json', 'Oracle cross-check, 20,000 cases'],
    ['timeout_c.c', 'Firmware routines in C'], ['timeout_asm.S', 'Assembly twins'], ['read64.S', '64-bit read routines'], ['oracle.py', 'The oracle'], ['INTERFACE.md', 'Specification']
  ] : []
  const shown = files.filter(([f, d]) => !q || (f + d).toLowerCase().includes(q.toLowerCase()))

  return <div className="page">
    <div className="kicker">Evidence / every number has a file</div>
    <h1 className="big" style={{ fontSize: 'clamp(44px,4.4vw,66px)' }}>{'Real code.\nReal history.'}</h1>
    <p className="lead">Functions copied from public open-source firmware, before and after their maintainers fixed them, run through the same campaign. We reproduced these histories; we did not discover them.</p>

    <div className="g g111" style={{ marginBottom: 24 }} data-tour="story">
      {STORY.map(([title, names, note]) => <section key={title} className="card">
        <h3>{title}</h3>
        <table className="t"><tbody>{names.split(',').map(n => <tr key={n}><td>{REAL_TITLE[n]?.split('· ')[1] ?? n}<div className="mono muted" style={{ fontSize: 11 }}>{n}</div></td>
          <td className="mono" style={{ textAlign: 'right', fontSize: 20, color: fails[n]?.f ? 'var(--coral)' : 'var(--mint)' }}>{fails[n] ? fails[n].f : '…'}<div className="muted" style={{ fontSize: 11 }}>of {fails[n] ? fmt(fails[n].n) : '…'} cases</div></td></tr>)}</tbody></table>
        <p className="dim" style={{ fontSize: 14 }}>{note}</p>
      </section>)}
    </div>
    <p className="muted" style={{ fontSize: 13, marginTop: -10 }}><span className="src RECORDED">RECORDED</span> {rw ? `${rw.file} · ${fmt(rw.cases)} cases in ${rw.meta.seconds} s · failures recounted in your browser` : 'loading…'} · <button className="link" style={{ fontSize: 13 }} onClick={() => app.openFile('realworld.c', 'Ported routines with source links')}>see the ported code ↗</button></p>

    <section className="card" style={{ marginTop: 18 }}>
      <h3>Comparison with other tools</h3>
      <ToolTable cmp={cmp} />
    </section>

    <section className="card" style={{ marginTop: 24 }}>
      <div className="row" style={{ justifyContent: 'space-between' }}><h3 style={{ margin: 0 }}>All evidence files</h3>
        <input className="small-in" style={{ width: 260 }} placeholder="Search files" value={q} onChange={e => setQ(e.target.value)} aria-label="Search files" /></div>
      <div className="scrollx"><table className="t" style={{ marginTop: 10 }}><thead><tr><th>File</th><th>What it is</th><th></th></tr></thead>
        <tbody>{shown.map(([f, d]) => <tr key={f} className="click" tabIndex={0} onClick={() => app.openFile(f, d)} onKeyDown={e => e.key === 'Enter' && app.openFile(f, d)}>
          <td className="mono" style={{ fontSize: 12.5 }}>{f}</td><td>{d}</td><td><a href={`evidence/${encodeURIComponent(f)}`} download onClick={e => e.stopPropagation()}>download</a></td></tr>)}</tbody></table></div>
      <p className="muted" style={{ fontSize: 13 }}>Copies of the original files from <span className="mono">results/</span> and the paper’s evidence package, unedited. Machine paths inside some reports were shortened to file names.</p>
    </section>
  </div>
}
