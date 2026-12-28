import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import Guard from '../components/Guard'
import { hasWebGL } from '../webgl'
import { useApp } from '../App'
import { fmt, isFail, load, Run } from '../lib'

const Fix3D = lazy(() => import('../components/Fix3D'))
const pop = (x: number) => { let c = 0; while (x) { c += x & 1; x >>= 1 } return c }

export default function WrapFix() {
  const app = useApp()
  const [wf, setWf] = useState<any>(null)
  const [before, setBefore] = useState<Run | null>(null)
  const [after, setAfter] = useState<Run | null>(null)
  const [show, setShow] = useState<'old' | 'new'>('new')
  const [rk, setRk] = useState(0)
  const [pick, setPick] = useState<[number, number] | null>(null)
  useEffect(() => { load('wrapfix').then(setWf); load<Run>('run_main').then(setBefore); load<Run>('run_patched').then(setAfter) }, [])

  const site = wf?.sites?.[0]
  const words = useMemo(() => site ? site.old.map((o: string, i: number) => {
    const a = parseInt(o, 16), b = parseInt(site.new[i], 16)
    return { a, b, x: a ^ b, n: pop(a ^ b), addr: site.before[i].split(':')[0].trim(), oldAsm: site.before[i].split('\t').slice(2).join(' '), newAsm: site.after[i].split('\t').slice(2).join(' ') }
  }) : [], [site])
  const total = words.reduce((s: number, w: any) => s + w.n, 0)

  const stats = useMemo(() => {
    if (!before || !after) return null
    const f = (r: Run, n: string) => r.records.filter(x => x.routine === n && isFail(x.v)).length
    const b1 = 'up32_b1_deadline'
    const am = new Map(after.records.map(x => [x.id, x]))
    let agreeOk = 0, nOk = 0, otherSame = 0, otherN = 0
    const okIdx = new Map(after.records.filter(x => x.routine === 'up32_ok').map(x => [JSON.stringify(x.in), x]))
    for (const x of after.records) if (x.routine === b1) { const ok = okIdx.get(JSON.stringify(x.in)); if (ok) { nOk++; if (ok.v === x.v && JSON.stringify(ok.obs) === JSON.stringify(x.obs)) agreeOk++ } }
    const others = new Set<string>()
    for (const x of before.records) if (x.routine !== b1) { const y = am.get(x.id); otherN++; others.add(x.routine); if (y && y.v === x.v && JSON.stringify(y.obs) === JSON.stringify(x.obs)) otherSame++ }
    return { b: f(before, b1), a: f(after, b1), agreeOk, nOk, otherSame, otherN, others: others.size }
  }, [before, after])

  return <div className="page">
    <div className="g g46 hero"><div>
    <div className="kicker">WrapFix / binary repair</div>
    <h1 className="big" style={{ fontSize: 'clamp(44px,4.4vw,66px)' }}>{total ? `${total} bits.\nThe bug is gone.` : 'Loading…'}</h1>
    <p className="lead">WrapFix finds the absolute-deadline pattern in the compiled ELF and rewrites three Thumb-2 instructions in place, into a new file. The original stays untouched.</p>
      <div className="row" style={{ gap: 14 }}><div className="seg" role="group" aria-label="Program"><button aria-pressed={show === 'old'} onClick={() => setShow('old')}>Original</button><button aria-pressed={show === 'new'} onClick={() => setShow('new')}>Repaired</button></div><span className="dim" style={{ fontSize: 14 }}>Raised amber bits changed</span></div>
    </div>
      {hasWebGL && words.length > 0 && <Guard name="3D view" fallback={null}><div className="stage mini"><Suspense fallback={null}><Fix3D words={words} show={show} pick={pick} onPick={setPick} resetKey={rk} /></Suspense><div className="stage-tl"><button className="segbtn" onClick={() => setRk(k => k + 1)}>Reset camera</button></div></div></Guard>}
    </div>

    {site && <div className="g g13">
      <section className="card" aria-label="Changed bits" data-tour="bits">
        <div className="row" style={{ justifyContent: 'space-between', marginBottom: 10 }}>
          <h3 style={{ margin: 0 }}>{site.function} at {site.addr} · three 16-bit halfwords</h3>
          <div className="seg" role="group" aria-label="Show"><button aria-pressed={show === 'old'} onClick={() => setShow('old')}>Original</button><button aria-pressed={show === 'new'} onClick={() => setShow('new')}>Repaired</button></div>
        </div>
        {words.map((w: any, i: number) => <div key={i} style={{ margin: '16px 0', paddingBottom: 14, borderBottom: '1px solid var(--line)' }}>
          <div className="row" style={{ justifyContent: 'space-between', marginBottom: 8 }}>
            <span className="mono" style={{ fontSize: 15 }}>{w.addr}: <span style={{ color: show === 'old' ? 'var(--coral)' : 'var(--mint)' }}>{(show === 'old' ? w.a : w.b).toString(16).padStart(4, '0')}</span> · {show === 'old' ? w.oldAsm : w.newAsm}</span>
            <span className="mono" style={{ color: 'var(--amber)', fontSize: 14 }}>{w.n} bit{w.n === 1 ? '' : 's'} changed</span>
          </div>
          <div className="bits big">{[0, 1].map(byte => <div className="byte" key={byte}>{Array.from({ length: 8 }, (_, k) => {
            const bit = 15 - (byte * 8 + k), v = ((show === 'old' ? w.a : w.b) >> bit) & 1, ch = (w.x >> bit) & 1
            return <button key={k} className={'bit' + (v ? ' on' : '') + (ch ? ' chg' : '')} style={{ border: pick && pick[0] === i && pick[1] === bit ? '1px solid var(--amber)' : 0, cursor: 'pointer' }}
              onClick={() => setPick([i, bit])} aria-label={`bit ${bit} ${ch ? 'changed' : 'unchanged'}`}>{v}</button>
          })}</div>)}</div>
        </div>)}
        <p className="dim" style={{ fontSize: 14 }}>{pick ? `Halfword ${pick[0] + 1}, bit ${pick[1]}: ${((words[pick[0]].x >> pick[1]) & 1) ? `changed from ${(words[pick[0]].a >> pick[1]) & 1} to ${(words[pick[0]].b >> pick[1]) & 1}` : 'unchanged'}.` : 'Click a bit to inspect it.'} Changed bits are computed in your browser as old XOR new: {words.map((w: any) => w.n).join(' + ')} = {total}{wf.sites[0].bits_flipped === total ? ', matching the report.' : ` (the report says ${wf.sites[0].bits_flipped}).`}</p>
      </section>

      <section className="card" aria-label="What the instructions mean">
        <h3>What changed</h3>
        <table className="t mono" style={{ fontSize: 13 }}>
          <thead><tr><th>Original</th><th>Repaired</th></tr></thead>
          <tbody>{site.before.map((l: string, i: number) => <tr key={i}><td>{l.split('\t').slice(1).join(' ')}</td><td>{site.after[i].split('\t').slice(1).join(' ')}</td></tr>)}</tbody>
        </table>
        <p style={{ fontSize: 15 }}>Before: <span className="mono">deadline = start + timeout</span>, then an unsigned <span className="mono">hi</span> compare against <span className="mono">now</span>: wrong once the deadline wraps.</p>
        <p style={{ fontSize: 15 }}>After: <span className="mono">elapsed = now − start</span> (subs), then compare with the timeout using carry-clear <span className="mono">cc</span>: correct across the wrap. Same size, so no other address moves.</p>
        <p className="muted" style={{ fontSize: 13 }}>Supported scope: this one recognised Thumb-2 idiom. Anything else is reported, not patched.</p>
      </section>
    </div>}

    {stats && wf && <section className="card" style={{ marginTop: 24 }} data-tour="retest">
      <h3>Re-tested on QEMU <span className="src RECORDED">RECORDED</span></h3>
      <div className="stats">
        <div className="stat"><div className="n" style={{ color: 'var(--coral)' }}>{stats.b}</div><div className="l">B1 failures before</div></div>
        <div className="stat"><div className="n" style={{ color: 'var(--mint)' }}>{stats.a}</div><div className="l">B1 failures after</div></div>
        <div className="stat"><div className="n">{stats.agreeOk}/{stats.nOk}</div><div className="l">patched B1 cases identical to up32_ok</div></div>
        <div className="stat"><div className="n">{fmt(stats.otherSame)}/{fmt(stats.otherN)}</div><div className="l">cases of the other {stats.others} routines unchanged</div></div>
        {wf?.acceptance && <div className="stat"><div className="n">{wf.acceptance.passed}/{wf.acceptance.total}</div><div className="l">P4 acceptance checks</div></div>}
      </div>
      <p className="muted" style={{ fontSize: 13 }}>All counts recomputed in your browser from the two campaign logs. Input ELF sha256 {wf?.input_sha256?.slice(0, 16)}… → output {wf?.output_sha256?.slice(0, 16)}…</p>
      <div className="row" style={{ gap: 18, flexWrap: 'wrap' }}>
        <button className="link" onClick={() => app.openFile(wf.file, 'WrapFix report')}>Patch report ↗</button>
        <button className="link" onClick={() => app.openFile(wf.test_file, 'P4 acceptance test')}>Acceptance log ↗</button>
        {wf.sabotage_file && <button className="link" onClick={() => app.openFile(wf.sabotage_file, 'Sabotage check (a wrong patch must be caught)')}>Sabotage check ↗</button>}
        <span className="muted" style={{ fontSize: 13 }}>Live patching is not exposed in the website. To repeat it: <span className="mono">python3 harness/wrapfix.py patch firmware/build/wrapscope.elf results/patched.elf</span></span>
      </div>
    </section>}
  </div>
}
