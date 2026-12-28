import { useEffect, useMemo, useState } from 'react'
import { useApp } from '../App'
import { BUCKETS, bucketOf, fmt, hex, isFail, load, Rec, Routine, routineTitle, Run, VCOLOR, wrapDistance } from '../lib'

const RUNS: [string, string][] = [['run_main', 'Main campaign'], ['run_patched', 'After WrapFix'], ['run_realworld', 'With real-world routines']]
const VERDICTS = ['PASS', 'FAIL_EARLY', 'FAIL_LATE', 'FAIL_HANG', 'FAIL_TORN', 'OUT_OF_CONTRACT']

export default function Campaign() {
  const app = useApp()
  const [which, setWhich] = useState('run_main')
  const [run, setRun] = useState<Run | null>(null)
  const [routines, setRoutines] = useState<Record<string, Routine>>({})
  const [cmp, setCmp] = useState<any>({})
  const [cell, setCell] = useState<[string, number] | null>(null)
  const [vf, setVf] = useState<string[]>([])
  const [q, setQ] = useState('')
  useEffect(() => { load<Routine[]>('routines').then(rs => setRoutines(Object.fromEntries(rs.map(r => [r.name, r])))); load('comparisons').then(setCmp) }, [])
  useEffect(() => {
    let current = true
    setRun(null); setCell(null)
    load<Run>(which).then(data => { if (current) setRun(data) })
    return () => { current = false }
  }, [which])

  const grid = useMemo(() => {
    if (!run || !Object.keys(routines).length) return null
    const rows: Record<string, { n: number[]; fail: number[]; ooc: number[] }> = {}
    for (const r of run.records) {
      const b = bucketOf(wrapDistance(r, routines))
      const g = rows[r.routine] ??= { n: [0, 0, 0, 0, 0], fail: [0, 0, 0, 0, 0], ooc: [0, 0, 0, 0, 0] }
      g.n[b]++; if (isFail(r.v)) g.fail[b]++; if (r.v === 'OUT_OF_CONTRACT') g.ooc[b]++
    }
    return Object.entries(rows).sort((a, b) => routines[a[0]].id - routines[b[0]].id)
  }, [run, routines])

  const twins = useMemo(() => {
    if (!run || !Object.keys(routines).length) return null
    const key = (r: Rec) => JSON.stringify(r.in)
    const idx = new Map<string, Rec>(); run.records.forEach(r => idx.set(r.routine + key(r), r))
    let n = 0, same = 0
    for (const r of run.records) {
      const t = routines[r.routine]?.twin; if (!t) continue
      const c = idx.get(t + key(r)); if (!c) continue
      n++; if (c.v === r.v && JSON.stringify(c.obs) === JSON.stringify(r.obs)) same++
    }
    return { n, same }
  }, [run, routines])

  const rows = useMemo(() => {
    if (!run) return []
    return run.records.filter(r => (!cell || (r.routine === cell[0] && bucketOf(wrapDistance(r, routines)) === cell[1])) &&
      (!vf.length || vf.includes(r.v)) &&
      (!q || String(r.id) === q.trim() || r.routine.includes(q.trim()) || JSON.stringify(r.in).includes(q.trim())))
  }, [run, cell, vf, q, routines])

  const counts = run?.counts_recalculated ?? {}
  const metaMatch = run?.meta.counts && VERDICTS.every(v => (run.meta.counts![v] ?? 0) === (counts[v] ?? 0))
  const rs = cmp.random_start, ob = cmp.oracle_bruteforce

  return <div className="page">
    <div className="g g11 hero"><div>
    <div className="kicker">Campaign / verification quality</div>
    <h1 className="big" style={{ fontSize: 'clamp(44px,4.4vw,66px)' }}>{run ? `${fmt(run.cases)} cases.\nEvery one judged.` : 'Loading…'}</h1>
      <p className="lead">Each case is one start value, timeout and poll step run on QEMU and checked by an oracle that never sees the firmware.</p></div>
      <Zoom />
    </div>
    <div className="row" style={{ gap: 8, marginBottom: 18, flexWrap: 'wrap' }}>
      {RUNS.map(([k, l]) => <button key={k} className="chip" aria-pressed={which === k} onClick={() => setWhich(k)}>{l}</button>)}
      {run && <button className="link" style={{ marginLeft: 12, fontSize: 14 }} onClick={() => app.openFile(run.file, run.label)}>{run.file} ↗</button>}
    </div>

    {run && <>
      <div className="stats" style={{ marginBottom: 10 }}>
        <div className="card stat"><div className="n">{fmt(run.cases)}</div><div className="l">cases · {run.meta.seconds} s on QEMU</div></div>
        {VERDICTS.map(v => <div key={v} className="card stat"><div className="n" style={{ color: VCOLOR[v] }}>{fmt(counts[v] ?? 0)}</div><div className="l">{v}</div></div>)}
      </div>
      <p className="muted" style={{ fontSize: 13, margin: '0 0 26px' }}>
        <span className="src RECORDED">RECORDED</span> {run.label}. Counts recounted in your browser from the {fmt(run.records.length)} records {metaMatch ? 'and they match the run’s own metadata' : '(the run’s metadata has no counts to compare)'} · ELF {run.meta.elf_sha256?.slice(0, 12)}… · git {run.meta.git_commit ?? '—'} · {run.meta.tools?.qemu ?? ''}
      </p>

      <div className="g g135">
        <section className="card" aria-label="Failure heatmap" data-tour="heat">
          <h3>Where failures happen</h3>
          <p className="muted" style={{ fontSize: 13, marginTop: 0 }}>Columns: ticks between the start value and the counter wrapping. Cells: failures / judged cases (out-of-contract cases are not judged). Click a cell to list its cases.</p>
          <div style={{ overflowX: 'auto' }}>
            <table className="t" style={{ fontSize: 13 }}>
              <thead><tr><th>Routine</th>{BUCKETS.map(b => <th key={b.label} style={{ textAlign: 'center' }}>{b.label}</th>)}</tr></thead>
              <tbody>{grid?.map(([name, g]) => <tr key={name}>
                <td title={name}><span className="mono" style={{ fontSize: 12 }}>{name}</span><div className="muted" style={{ fontSize: 11 }}>{routineTitle(routines[name])}</div></td>
                {g.n.map((n, b) => {
                  const judged = n - g.ooc[b], f = g.fail[b], on = cell && cell[0] === name && cell[1] === b
                  const bg = !n ? 'transparent' : f ? `rgba(255,98,92,${0.18 + 0.6 * f / Math.max(1, judged)})` : judged ? 'rgba(101,224,163,.12)' : 'rgba(145,152,161,.12)'
                  return <td key={b} style={{ textAlign: 'center', padding: 3 }}>
                    {n ? <button onClick={() => setCell(on ? null : [name, b])} aria-pressed={!!on} title={`${f} failures of ${judged} judged, ${g.ooc[b]} out of contract`}
                      style={{ width: '100%', minWidth: 64, border: on ? '1.5px solid var(--amber)' : '1px solid transparent', background: bg, borderRadius: 4, padding: '6px 4px', cursor: 'pointer', font: '500 12px var(--mono)' }}>
                      {f}/{judged}{g.ooc[b] ? <span className="muted"> +{g.ooc[b]}</span> : null}</button> : <span className="muted">·</span>}
                  </td>
                })}
              </tr>)}</tbody>
            </table>
          </div>
        </section>

        <section className="card" aria-label="Cases">
          <h3>{cell ? `${cell[0]} · ${BUCKETS[cell[1]].label} ticks from the wrap` : 'All cases'} <span className="muted" style={{ fontWeight: 400, fontSize: 14 }}>({fmt(rows.length)})</span></h3>
          <div className="chips" style={{ margin: '8px 0' }}>{VERDICTS.map(v => <button key={v} className="chip" aria-pressed={vf.includes(v)} onClick={() => setVf(f => f.includes(v) ? f.filter(x => x !== v) : [...f, v])}>{v}</button>)}</div>
          <input className="small-in" placeholder="Search case id, routine or value" value={q} onChange={e => setQ(e.target.value)} aria-label="Search cases" style={{ marginBottom: 8 }} />
          <div style={{ maxHeight: 420, overflow: 'auto' }}>
            <table className="t" style={{ fontSize: 12.5 }}>
              <thead><tr><th>#</th><th>routine</th><th>start</th><th>T / step</th><th>verdict</th></tr></thead>
              <tbody>{rows.slice(0, 300).map(r => {
                const rt = routines[r.routine]
                return <tr key={r.id} className="click" tabIndex={0} title="Open in Experiment"
                  onKeyDown={e => e.key === 'Enter' && open(r)} onClick={() => open(r)}>
                  <td className="mono">{r.id}</td><td className="mono">{r.routine}</td>
                  <td className="mono">{r.api === 'read64' ? hex(BigInt(r.in.origin64), 64) : hex(BigInt(r.in.origin), rt?.width ?? 32)}</td>
                  <td className="mono">{r.api === 'read64' ? (r.in.inject ? 'inject' : '—') : `${r.in.timeout} / ${r.in.poll_step}`}</td>
                  <td className="mono" style={{ color: VCOLOR[r.v] }}>{r.v}</td></tr>
              })}</tbody>
            </table>
            {rows.length > 300 && <p className="muted" style={{ fontSize: 12 }}>Showing the first 300. Narrow with a cell, a verdict or the search.</p>}
          </div>
        </section>
      </div>
    </>}

    <div className="g g11" style={{ marginTop: 24 }}>
      <section className="card">
        <h3>Can the oracle be trusted?</h3>
        <p className="dim" style={{ fontSize: 15 }}>Specification → independent oracle → expected result → compared with what the firmware did. The oracle is 90 lines of Python written from <span className="mono">spec/INTERFACE.md</span>, never from the firmware.</p>
        <table className="t"><tbody>
          <tr><td>Oracle vs a tick-by-tick simulation of the specification</td><td className="mono">{ob ? `${fmt(ob.cases)} random cases · ${ob.mismatches} mismatches` : '—'}</td></tr>
          <tr><td>C and assembly versions of the correct routines</td><td className="mono">{twins ? `${twins.same}/${twins.n} identical` : '—'} <span className="src DERIVED">recounted here</span></td></tr>
        </tbody></table>
        <p className="muted" style={{ fontSize: 13 }}>Agreement in tests is evidence, not proof: a mistake shared by the specification and the oracle would not show up.</p>
        <div className="row" style={{ gap: 16 }}>
          <button className="link" onClick={() => app.openFile('oracle_bruteforce.out.json', '20,000-case oracle cross-check')}>Cross-check result ↗</button>
          <button className="link" onClick={() => app.openFile('oracle_bruteforce.py', 'Cross-check script')}>Script ↗</button>
          <button className="link" onClick={() => app.openFile('INTERFACE.md', 'Specification (spec/INTERFACE.md)')}>Specification ↗</button>
        </div>
      </section>
      <section className="card">
        <h3>Why chosen start values beat random ones</h3>
        {rs ? <table className="t"><tbody>
          <tr><td>B1, 32-bit (reference case T = 500, step 1)</td><td className="mono">{fmt(rs.B1_failing_in_top_and_bottom_5000)} failing starts of 2<sup>32</sup></td></tr>
          <tr><td>B4, 16-bit (all 65,536 starts tried)</td><td className="mono">{fmt(rs.B4_failing_starts)} of {fmt(rs.B4_space)}</td></tr>
          <tr><td>B6, torn 64-bit read</td><td className="mono">{rs.B6_failing_low_words} low-word value of 2<sup>32</sup></td></tr>
        </tbody></table> : <p className="muted">—</p>}
        <p style={{ fontSize: 15 }}>A uniformly random start hits B1 with probability 500 / 2<sup>32</sup> ≈ 1.2 × 10<sup>−7</sup>: about 8.6 million tries on average. Even 200,000 uniform tries would catch it only about 2.3 % of the time. <span className="src DERIVED">DERIVED</span></p>
        <p className="muted" style={{ fontSize: 13 }}>The 200,000 random starts in our script were drawn from the middle of the range (away from the top and bottom 5,000), to confirm failures occur only near the wrap. They are not a uniform random-testing experiment.</p>
        <button className="link" onClick={() => app.openFile('random_start.out.json', 'Random-start analysis output')}>Analysis output ↗</button>
      </section>
    </div>

    <section className="card" style={{ marginTop: 24 }} data-tour="tools">
      <h3>Other tools on the same six C faults (B1–B5, B8)</h3>
      <ToolTable cmp={cmp} />
    </section>
  </div>

  function open(r: Rec) {
    if (r.api === 'read64') app.openCase({ recordFile: run?.file, recordId: r.id, routine: r.routine, origin64: r.in.origin64, inject: r.in.inject })
    else { const rt = routines[r.routine]; app.openCase({ recordFile: run?.file, recordId: r.id, routine: r.routine, origin: hex(BigInt(r.in.origin), rt?.width ?? 32), timeout: String(r.in.timeout), poll_step: String(r.in.poll_step), max_ticks: String(r.in.max_ticks) }) }
  }
}

export function ToolTable({ cmp }: { cmp: any }) {
  const app = useApp()
  const ck = cmp.checkers || {}
  const faults = ['up32_b1_deadline', 'up32_b2_equality', 'up32_b3_signed', 'up16_b4_nomask', 'down24_b5_direction', 'up32_b8_offbyone']
  const oks = ['up32_ok', 'up16_ok', 'down24_ok']
  const cnt = (p: string, names: string[], v: string) => names.filter(n => ck[`${p}_${n}.txt`] === v).length
  return <>
    <div className="scrollx"><table className="t">
      <thead><tr><th>Method</th><th>Faults flagged</th><th>Correct routines flagged</th><th>Evidence</th></tr></thead>
      <tbody>
        <tr><td>cppcheck, clang-tidy, GCC -fanalyzer, clang -Weverything</td><td className="mono">0 / 6</td><td className="mono">0 / 3 <span className="muted">(5 style warnings, none about timing)</span></td><td><button className="link" onClick={() => app.openFile('summary.txt', 'Static analysis summary')}>summary ↗</button></td></tr>
        <tr><td>CBMC, built-in overflow checks only</td><td className="mono">{cnt('ovf', faults, 'FAILED')} / 6</td><td className="mono" style={{ color: 'var(--coral)' }}>{cnt('ovf', oks, 'FAILED')} / 3 (false alarms)</td><td><button className="link" onClick={() => app.openFile('ovf_up32_ok.txt', 'CBMC overflow check · up32_ok')}>example ↗</button></td></tr>
        <tr><td>UBSan unsigned-overflow on WrapScope’s inputs</td><td className="mono">6 / 6</td><td className="mono" style={{ color: 'var(--coral)' }}>3 / 3 (false alarms)</td><td><button className="link" onClick={() => app.openFile('ubsan_wrapscope_inputs.txt', 'UBSan output')}>output ↗</button></td></tr>
        <tr style={{ background: 'rgba(101,224,163,.06)' }}><td><b>CBMC with our oracle property</b></td><td className="mono" style={{ color: 'var(--mint)' }}>{cnt('cbmc', faults, 'FAILED')} / 6 · under 0.1 s each</td><td className="mono">{cnt('cbmc', oks, 'FAILED')} / 3</td><td><button className="link" onClick={() => app.openFile('cbmc_up32_b1_deadline.txt', 'CBMC with property · B1')}>B1 ↗</button></td></tr>
        <tr><td><b>WrapScope</b> (compiled ARM, QEMU)</td><td className="mono">6 / 6 + B6 (assembly)</td><td className="mono">0 / 3</td><td>this site</td></tr>
      </tbody>
    </table></div>
    <p className="dim" style={{ fontSize: 14, marginBottom: 0 }}>CBMC is excellent here once it is given the right property, and we say so. The difference is what is checked: CBMC reasons about the C source; WrapScope observes the compiled ARM instructions running, including B6, which is assembly CBMC does not analyse here. They answer related but different questions.</p>
  </>
}

// Where B1 fails in the reference case (T = 500, step 1): drawn from the exact counts.
function Zoom() {
  return <figure className="zoomfig" data-tour="zoom" aria-label="Of about 4.3 billion start values, only the last 500 fail">
    <svg viewBox="0 0 640 250" width="100%" role="img" aria-hidden="true">
      <text x="20" y="30" className="z1">Every possible start value for B1</text>
      <rect x="20" y="48" width="600" height="26" rx="4" fill="#23303a" stroke="var(--line2)" />
      <rect x="618.6" y="44" width="1.4" height="34" fill="var(--coral)" />
      <text x="20" y="96" className="z2">0x00000000</text><text x="620" y="34" textAnchor="end" className="z2">0xFFFFFFFF</text>
      <path d="M619 78 L20 170 L620 170 Z" fill="var(--amber)" opacity=".10" /><path d="M619 78 L20 170 M619 78 L620 170" stroke="var(--amber)" strokeWidth="1.2" fill="none" />
      <rect x="20" y="170" width="300" height="46" rx="4" fill="rgba(101,224,163,.22)" stroke="var(--mint)" /><rect x="320" y="170" width="300" height="46" rx="4" fill="rgba(255,98,92,.38)" stroke="var(--coral)" />
      <text x="170" y="199" textAnchor="middle" className="z1">passes</text><text x="470" y="199" textAnchor="middle" className="z1">fails: 500 values</text>
      <text x="320" y="240" textAnchor="middle" className="z3">0xFFFFFE0C, the first start that fails</text><path d="M320 218 v8" stroke="var(--amber)" strokeWidth="2" />
    </svg>
    <figcaption className="muted" style={{ fontSize: 13 }}>Lower bar: only the last 1,000 of 4,294,967,296 values. The red line above is drawn wider than its true size.</figcaption>
  </figure>
}
