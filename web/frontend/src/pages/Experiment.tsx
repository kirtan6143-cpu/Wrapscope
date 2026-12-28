import { lazy, Suspense, useEffect, useMemo, useState } from 'react'
import { useApp } from '../App'
import { hex, Inputs, isFail, load, oracleTimeout, parseBig, Rec, Routine, routineTitle, Run, runLive, sameInput, Source, VCOLOR } from '../lib'
import { explain, scaleOf, side } from '../explain'
import Guard from '../components/Guard'
import { hasWebGL } from '../webgl'
import Board2D from '../components/Board2D'
import type { Part } from '../components/Board3D'
const Board3D = lazy(() => import('../components/Board3D'))

const DEFAULT: Inputs = { routine: 'up32_b1_deadline', origin: '0xFFFFFE0C', timeout: '500', poll_step: '1', max_ticks: '503', origin64: '0', inject: true }

interface Result { source: Source; recs: Rec[]; file?: string; files?: string[]; stem?: string; gdb?: string[]; seconds?: number; wall?: number; elf?: string; runLabel?: string }

function fromLive(r: any): Rec {
  return { id: r.case_id, rid: r.routine_id, routine: r.routine, api: r.api, in: r.case, obs: r.observed, exp: r.expected, v: r.verdict }
}

const INSPECT: Record<Part, { name: string; what: string; why: string; ref: string }> = {
  cpu: { name: 'Cortex-M3 (QEMU mps2-an385)', what: 'Runs the compiled ARM routine under test, instruction by instruction.', why: 'The bug lives in these instructions: an add, an unsigned compare and a conditional move.', ref: 'firmware/routines/timeout_c.c → web/build/wrapscope.elf' },
  ram: { name: 'RAM mailbox', what: 'A fixed region in RAM. GDB writes one test case into it and reads the result back.', why: 'Tests are injected without changing the firmware. Nothing here is a physical probe.', ref: 'firmware/ws_mailbox.h · harness/gdb_driver.py' },
  counter: { name: 'ws_counter · counter variable', what: 'A 32-bit variable in RAM, not a hardware timer. The firmware advances it by poll_step between checks, so time is simulated exactly.', why: 'GDB sets where it starts (origin). Starting near the top is what exposes rollover bugs.', ref: 'spec/INTERFACE.md section 1' },
  link: { name: 'GDB link to the host', what: 'QEMU’s GDB stub over local TCP. The Python driver and the oracle run on the host laptop, not on the board.', why: 'The oracle never sees the firmware: it computes the expected result from the specification alone.', ref: 'harness/wrapscope.py · harness/oracle.py' }
}

export default function Experiment() {
  const app = useApp()
  const [routines, setRoutines] = useState<Record<string, Routine>>({})
  const [runs, setRuns] = useState<Run[]>([])
  const [inp, setInp] = useState<Inputs>(() => ({ ...DEFAULT, ...app.pending }))   // a case opened from Campaign
  const [autoBudget, setAutoBudget] = useState(!app.pending)
  const [result, setResult] = useState<Result | null>(null)
  const [failed, setFailed] = useState(false)
  const patched = inp.recordFile?.includes('p4-patched-') ?? false
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const [view, setView] = useState<'3d' | '2d'>(hasWebGL ? '3d' : '2d')
  const [sel, setSel] = useState<Part | null>(null)
  const [resetKey, setResetKey] = useState(0)
  const [compare, setCompare] = useState(true)
  const [open3d, setOpen3d] = useState(true)
  const [base, setBase] = useState<'hex' | 'dec'>('hex')

  useEffect(() => {
    load<Routine[]>('routines').then(rs => setRoutines(Object.fromEntries(rs.map(r => [r.name, r]))))
    Promise.all(['run_onetick', 'run_main', 'run_realworld', 'run_patched'].map(n => load<Run>(n).catch(() => null))).then(r => setRuns(r.filter(Boolean) as Run[]))
  }, [])
  useEffect(() => { app.clearPending() }, [])

  const r = routines[inp.routine]
  const W = r?.width ?? 32
  const P = 1n << BigInt(W)
  const o = parseBig(inp.origin), T = parseBig(inp.timeout), S = parseBig(inp.poll_step), M = parseBig(inp.max_ticks)
  const valid = !!r && (r.api === 'read64' ? parseBig(inp.origin64) !== null && parseBig(inp.origin64)! < (1n << 64n)
    : o !== null && T !== null && S !== null && M !== null && o < P && T < P && S >= 1n && S < P && M < (1n << 31n))
  const problem = !r ? '' : r.api === 'read64' ? (valid ? '' : 'Start must be 0 … 2^64 − 1') :
    o === null || o >= P ? `Start must be 0 … ${hex(P - 1n, W)}` : T === null || T >= P ? `Timeout must be 0 … ${hex(P - 1n, W)}` :
    S === null || S < 1n || S >= P ? 'Poll step must be at least 1' : M === null || M >= (1n << 31n) ? 'Budget must be below 2^31' : ''

  // keep a sufficient budget (F + 3 steps, as in the campaign) unless the user sets one
  useEffect(() => {
    if (!autoBudget || T === null || S === null || S < 1n) return
    const F = ((T + S - 1n) / S) * S
    setInp(i => ({ ...i, max_ticks: String(F + 3n * S) }))
  }, [inp.timeout, inp.poll_step, autoBudget])

  // a recorded run for exactly these inputs, if one exists
  useEffect(() => {
    if (busy || failed || !valid) { setResult(null); return }
    if (result?.source === 'LIVE' && result.recs[0] && sameInput(result.recs[0], inp)) return
    for (const run of runs) {
      if (inp.recordFile ? run.file !== inp.recordFile : run.file.includes('p4-patched-')) continue
      const hit = run.records.find(x => (inp.recordId === undefined || x.id === inp.recordId) && sameInput(x, inp))
      if (hit) {
        const okName = r && compare ? Object.values(routines).find(x => x.correct && !x.twin && x.api === r.api && x.width === r.width && x.dir === r.dir)?.name : undefined
        const twin = okName && okName !== inp.routine ? run.records.find(x => sameInput(x, { ...inp, routine: okName })) : undefined
        setResult({ source: 'RECORDED', recs: twin ? [hit, twin] : [hit], file: run.file, seconds: run.meta.seconds, elf: run.meta.elf_sha256, runLabel: run.label })
        return
      }
    }
    setResult(null)
  }, [inp, runs, valid, compare, routines, failed, busy])

  const set = (k: keyof Inputs, v: any) => { setErr(''); setFailed(false); setInp(i => ({ ...i, recordFile: undefined, recordId: undefined, [k]: v })) }
  const nudge = (d: bigint) => {
    if (r?.api === 'read64') { const v = parseBig(inp.origin64) ?? 0n; set('origin64', String((v + d + (1n << 64n)) % (1n << 64n))); return }
    const v = parseBig(inp.origin) ?? 0n; const n = ((v + d) % P + P) % P
    set('origin', base === 'hex' ? hex(n, W) : n.toString())
  }
  const toggleBase = () => {
    const v = parseBig(inp.origin); if (v !== null) set('origin', base === 'hex' ? v.toString() : hex(v, W))
    setBase(b => (b === 'hex' ? 'dec' : 'hex'))
  }

  async function run() {
    setErr('')
    if (!valid) { setErr(problem); return }
    if (!app.hp?.ready) { setErr('No backend connected. Start web/backend/server.py on the Ubuntu laptop to run new inputs on QEMU. Recorded runs still work.'); return }
    setResult(null); setFailed(false); setBusy(true); app.setMode('RUNNING')
    try {
      const body = r!.api === 'read64'
        ? { routine: inp.routine, origin64: String(parseBig(inp.origin64)), inject: inp.inject, compare }
        : { routine: inp.routine, origin: String(o), timeout: String(T), poll_step: String(S), max_ticks: String(M), compare }
      const j = await runLive(body)
      setResult({ source: 'LIVE', recs: j.records.map(fromLive), files: j.files, stem: j.stem, gdb: j.gdb_tail, seconds: j.meta?.seconds, wall: j.wall_seconds, elf: j.meta?.elf_sha256 })
      app.setMode('LIVE')
    } catch (e: any) {
      setFailed(true); setResult(null)
      const h = await app.recheck()
      app.setMode(h?.ready ? 'ERROR' : 'DISCONNECTED')
      setErr(`Run failed: ${e.message}. No verdict is shown for a failed run.`)
    } finally { setBusy(false) }
  }

  // derived arithmetic (exact, BigInt)
  const ar = useMemo(() => {
    if (!r || r.api !== 'timeout' || o === null || T === null || o >= P || T >= P) return null
    if (r.dir === 'up') { const sum = o + T; return { op: '+', sum, carry: sum >= P ? 1 : 0, kept: sum % P } }
    const diff = o - T; return { op: '−', sum: diff, carry: diff < 0n ? 1 : 0, kept: ((diff % P) + P) % P }
  }, [r, o, T, P])
  const oracle = r?.api === 'timeout' && T !== null && S !== null && M !== null && S >= 1n ? oracleTimeout(W, T, S, M) : null
  const main = result?.recs[0]
  const twin = result?.recs[1]

  const said = main ? explain(main) : null
  const headline = said?.headline ?? (r?.api === 'read64' ? 'Read a 64-bit\ncounter in halves.' : `Wait ${T ?? '?'} ticks.\nDid it?`)
  const lead = said?.lead ?? (r?.api === 'read64' ? 'Pick a start value and run the read on QEMU.' : 'Set a start value near the top of the counter, then run it on QEMU.')

  const dis = (name: string) => load('disasm').then((d: any) => app.openFile(`disasm-${name}`, `ARM disassembly · ${name}`,
    { text: (app.hp?.elf && app.hp.elf.sha256 !== d.elf_sha256 ? 'Note: this listing was made from the build below. The firmware on this laptop was compiled separately, so its addresses may differ.\n\n' : '') + `${d.tool}\nELF sha256 ${d.elf_sha256}\n\n<${name}>:\n` + (d.routines[name] || ['(not in this ELF)']).join('\n') }))
  const openLog = () => {
    if (!result) { setErr('Run or pick a recorded case first.'); return }
    if (result.source === 'LIVE' && result.stem) app.openFile(`${result.stem}.gdb.txt`, 'GDB log of this live run', { live: true })
    else if (result.file) app.openFile(result.file, `${result.runLabel} · record`, { highlight: `"case_id": ${main?.id},` })
  }

  // the oracle preview for inputs that have not been run (DERIVED)
  const preview = !main && oracle && valid && r?.api === 'timeout'
    ? { routine: inp.routine, api: 'timeout', in: { max_ticks: Number(M), timeout: Number(T) }, obs: { status: 'NONE' }, exp: { status: oracle.status, fired_after: oracle.fired_after === null ? null : Number(oracle.fired_after) }, v: '' } : null
  const scaleMax = main ? scaleOf(twin ? [main, twin] : [main]) : preview ? scaleOf([preview]) : 1
  const bar = (label: string, rec: any, kind: 'obs' | 'exp', color: string) => {
    const d = rec ? side(rec, kind) : null
    const w = d ? Math.max(0.6, Math.min(100, d.until / scaleMax * 100)) : 0
    return <div className="tbar" key={label}>
      <span>{label}</span>
      <div className="track">{d && d.state !== 'none' && <div className={'fillbar' + (d.state === 'waiting' ? ' wait' : '')} style={{ width: `${w}%`, ['--c' as any]: color }} />}</div>
      <span className="mono val">{d ? d.text : 'not run'}</span>
    </div>
  }

  const insp = sel ? INSPECT[sel] : null
  const current = sel === 'ram' ? `origin ${inp.origin}, timeout ${inp.timeout}, poll_step ${inp.poll_step}, max_ticks ${inp.max_ticks}`
    : sel === 'counter' ? `starts at ${r?.api === 'read64' ? inp.origin64 : inp.origin}` : sel === 'cpu' ? `routine ${inp.routine}` : sel === 'link' ? (app.hp?.ready ? 'backend connected' : 'no backend (replay)') : ''
  const vcol = main ? VCOLOR[main.v] : 'var(--titanium)'

  return <div>
    <div className="page grid2" style={{ paddingBottom: 18 }}>
      <section aria-label="Experiment controls">
        <div className="kicker">{r ? routineTitle(r).replace(' · ', ' / ') : ''}</div>
        <h1 className="big" aria-live="polite" data-tour="headline">{headline}</h1>
        <p className="lead">{lead}</p>

        <fieldset disabled={busy} style={{border:0,padding:0,margin:0,minWidth:0}}>
        {patched && <p className="muted">Patched ELF · replay only. Editing the inputs returns to the original firmware.</p>}
        <label className="f" htmlFor="routine">Routine</label>
        <select id="routine" className="small-in" value={inp.routine} onChange={e => { set('routine', e.target.value); const nr = routines[e.target.value]; if (nr && nr.api === 'timeout') { const v = parseBig(inp.origin) ?? 0n; const P2 = 1n << BigInt(nr.width); if (v >= P2) set('origin', hex(P2 - 500n, nr.width)) } }} style={{ marginBottom: 10 }}>
          {['Planted faults', 'Correct references', 'Real-world (ported)'].map(g => <optgroup key={g} label={g}>
            {Object.values(routines).filter(x => g === 'Planted faults' ? !!x.bug : g === 'Correct references' ? x.correct : !!x.realworld)
              .map(x => <option key={x.name} value={x.name}>{routineTitle(x)} — {x.name}</option>)}
          </optgroup>)}
        </select>

        <div className="row" style={{ justifyContent: 'space-between' }}>
          <label className="f" htmlFor="origin">Start value {r?.api === 'timeout' ? `(${W}-bit, counts ${r.dir})` : '(64-bit)'}</label>
          {r?.api === 'timeout' && <button className="link" style={{ fontSize: 13 }} onClick={toggleBase}>show {base === 'hex' ? 'decimal' : 'hex'}</button>}
        </div>
        <div className="field" style={{ marginBottom: 8 }} data-tour="start">
          <button className="stepbtn" onClick={() => nudge(-1n)} aria-label="Start value minus one tick">−1</button>
          {r?.api === 'read64'
            ? <input id="origin" value={inp.origin64} onChange={e => set('origin64', e.target.value)} spellCheck={false} />
            : <input id="origin" value={inp.origin} onChange={e => set('origin', e.target.value)} spellCheck={false} aria-describedby="perr" />}
          <button className="stepbtn" onClick={() => nudge(1n)} aria-label="Start value plus one tick">+1</button>
        </div>
        {r?.api === 'timeout' ? <div className="row three" style={{ gap: 10, marginBottom: 10 }}>
          {[['timeout', 'Timeout (ticks)'], ['poll_step', 'Poll step'], ['max_ticks', 'Budget']].map(([k, l]) =>
            <div key={k} style={{ flex: 1 }}><label className="f" htmlFor={k} style={{ fontSize: 12, color: 'var(--titanium)', fontWeight: 500 }}>{l}{k === 'max_ticks' && autoBudget ? ' · auto' : ''}</label>
              <input id={k} className="small-in" value={(inp as any)[k]} onChange={e => { if (k === 'max_ticks') setAutoBudget(false); set(k as keyof Inputs, e.target.value) }} /></div>)}
        </div> : <label className="row" style={{ gap: 8, marginBottom: 12, fontSize: 14 }}>
          <input type="checkbox" checked={inp.inject} onChange={e => set('inject', e.target.checked)} /> Let the counter tick between the two half-reads (inject)
        </label>}
        <div className="row" style={{ gap: 8, marginBottom: 14, flexWrap: 'wrap' }}>
          {r?.api === 'timeout' && [['Zero', 0n], ['Half range', P / 2n], ['Last safe B1', P - (T ?? 0n) - 1n], ['First wrap B1', P - (T ?? 0n)], ['Max', P - 1n]].map(([l, v]) =>
            <button key={l as string} className="chip" onClick={() => set('origin', hex(((v as bigint) % P + P) % P, W))}>{l as string}</button>)}
        </div>

        <div className="row" style={{ gap: 22 }}>
          <button className="run" onClick={run} disabled={busy || patched} aria-describedby="perr">
            <svg width="16" height="18" viewBox="0 0 16 18" aria-hidden="true"><path d="M0 0l16 9-16 9z" fill="#1a1106" /></svg>{busy ? 'Running…' : patched ? 'Patched replay' : 'Run on QEMU'}
          </button>
          <label className="row" style={{ gap: 6, fontSize: 13 }}><input type="checkbox" checked={compare} onChange={e => setCompare(e.target.checked)} /> also run the correct routine</label>
          <button className="link" onClick={() => { setFailed(false); setInp({ ...DEFAULT }); setAutoBudget(true); setErr(''); setSel(null); setResetKey(k => k + 1); setBase('hex') }}>Reset</button>
        </div>
        </fieldset>
        <p id="perr" className="err" role="alert" style={{ marginTop: 10 }}>{err || problem}</p>
      </section>

      <section className="stage" data-tour="board" aria-label="Conceptual model of the emulated target">
        {view === '3d' && hasWebGL
          ? <Guard name="3D view" fallback={<div style={{ position: 'absolute', inset: '50px 10px 40px' }}><Board2D selected={sel} onSelect={setSel} running={busy} carry={ar ? String(ar.carry) : '–'} deadline={ar ? hex(ar.kept, W) : '–'} /></div>}><Suspense fallback={<div className="muted" style={{ padding: '70px 30px' }}>Loading the 3D model…</div>}>
              <Board3D selected={sel} onSelect={setSel} running={busy} resetKey={resetKey} open={open3d} />
            </Suspense></Guard>
          : <div style={{ position: 'absolute', inset: '30px 10px 40px' }}><Board2D selected={sel} onSelect={setSel} running={busy} carry={ar ? String(ar.carry) : '–'} deadline={ar ? hex(ar.kept, W) : '–'} /></div>}
        <div className="stage-tl">
          <div className="seg" role="group" aria-label="View">
            <button aria-pressed={view === '3d'} onClick={() => hasWebGL ? setView('3d') : setErr('WebGL is not available here: the 2D view is shown instead.')}>3D</button>
            <button aria-pressed={view === '2d'} onClick={() => setView('2d')}>2D · signal path</button>
          </div>
          {view === '3d' && <><button className="segbtn" onClick={() => setOpen3d(v => !v)}>{open3d ? 'Close the chip' : 'Open the chip'}</button><button className="segbtn reset" onClick={() => setResetKey(k => k + 1)}>Reset camera</button></>}
        </div>
        {insp && <div className="inspector" role="dialog" aria-label={insp.name}>
          <div className="row" style={{ justifyContent: 'space-between' }}><b>{insp.name}</b><button className="link" onClick={() => setSel(null)}>close</button></div>
          <p style={{ margin: '8px 0' }}>{insp.what}</p>
          <p className="dim" style={{ margin: '8px 0' }}>{insp.why}</p>
          <div className="mono muted" style={{ fontSize: 12 }}>{insp.ref}</div>
          {current && <div className="mono" style={{ fontSize: 12, marginTop: 8, color: 'var(--cyan)' }}>now: {current}</div>}
        </div>}
        <div className="stage-ui">
          {view === '3d' && <span className="hint">Drag to rotate · scroll to zoom · click a part</span>}
          <span><span className="src CONCEPTUAL">CONCEPTUAL</span> QEMU · conceptual model</span>
        </div>
      </section>
    </div>

    <div className="band">
      <section aria-label="Inside the register" data-tour="register">
        <div className="row" style={{ marginBottom: 14 }}><h2>Inside the register</h2><span className="tag">{r?.api === 'read64' ? '64-bit' : `${W}-bit`}</span><span className="src DERIVED">DERIVED</span></div>
        {ar ? <>
          <div className="mono" style={{ fontSize: 26, color: 'var(--cyan)', marginBottom: 12 }}>{hex(o!, W)} {ar.op} {hex(T!, W)}</div>
          <div className="row" style={{ alignItems: 'flex-end', gap: 14 }}>
            <div style={{ textAlign: 'center' }}><div className="carry" style={{ opacity: ar.carry ? 1 : 0.35 }}>{ar.carry}</div><div style={{ fontSize: 13, color: 'var(--amber)', marginTop: 4 }}>{r!.dir === 'up' ? 'Carry out' : 'Borrow'}</div></div>
            <div style={{ width: 1, alignSelf: 'stretch', borderLeft: '1px dashed var(--line2)' }} />
            <div>
              <div className="bits">{Array.from({ length: W / 8 }, (_, b) => {
                const byte = Number((ar.kept >> BigInt((W / 8 - 1 - b) * 8)) & 0xFFn)
                return <div className="byte" key={b}>{Array.from({ length: 8 }, (_, i) => { const on = (byte >> (7 - i)) & 1; return <span key={i} className={'bit' + (on ? ' on' : '')}>{on}</span> })}</div>
              })}</div>
              <div style={{ fontSize: 14, marginTop: 6 }} className="dim">{r!.bug === 'B1' && !patched ? 'Stored deadline' : 'Target counter'} · <span className="mono">{hex(ar.kept, W)}</span></div>
            </div>
          </div>
          <p style={{ margin: '14px 0 0', fontSize: 15 }}>
            {r!.correct ? <>Elapsed ticks = <span className="mono">({r!.dir === 'down' ? 'start − now' : 'now − start'}) mod 2^{W}</span>. Compare elapsed ticks with the timeout. The target above is shown for reference only.</>
              : r!.bug === 'B1' && !patched ? (ar.carry
                ? <>The carry falls outside the {W}-bit counter. The wrapped deadline is already below the start, so the first check succeeds.</>
                : <>The deadline fits in {W} bits. A skipped poll can still miss the deadline before rollover.</>)
              : patched && r!.bug === 'B1' ? <>The patch compares (now − start) mod 2^{W} with the timeout. The target above illustrates the original calculation.</>
              : <>This is the counter value after the requested interval, modulo 2^{W}. The routine may check time differently. {ar.carry ? 'The interval crosses rollover.' : ''}</>}
          </p>
        </> : <p className="muted">{r?.api === 'read64' ? 'B6 reads high then low without a retry. If the low word wraps between loads, the combined value can be wrong. The reference reads high, low, high and retries if the high words differ.' : 'Enter a valid start value and timeout to see the arithmetic.'}</p>}
      </section>
      <div className="vrule" />
      <section aria-label="Timing comparison" data-tour="timing">
        <div className="row" style={{ marginBottom: 6, flexWrap: 'wrap' }}>
          <h2>{r?.api === 'read64' ? 'Value comparison' : 'Timing comparison'}</h2>
          {main && <span className="vbadge" style={{ color: vcol, borderColor: vcol }}>{main.v}</span>}
          {result && <span className={`src ${result.source}`}>{result.source}</span>}
          {!result && valid && <span className="src DERIVED">{busy ? 'RUNNING' : failed ? 'ERROR · no verdict' : 'DERIVED · not run yet'}</span>}
        </div>
        <p className="muted" style={{ margin: '0 0 6px', fontSize: 13 }}>
          {result?.source === 'LIVE' ? `Fresh run on QEMU · ${result.recs.length} case(s) · ${result.seconds ?? '?'} s in the launcher · ELF ${result.elf?.slice(0, 12)}…`
            : result?.source === 'RECORDED' ? `Recorded in ${result.file} · ${result.runLabel}`
            : busy ? 'Waiting for QEMU.' : failed ? 'Only the calculated oracle preview is available.' : valid ? 'No run for these inputs yet. The oracle line below is computed in your browser from the specification.' : ''}
        </p>
        {r?.api === 'read64' ? <div className="mono" style={{ fontSize: 15, lineHeight: 1.9 }}>
          {main ? <>
            <div>{main.routine}: returned <span style={{ color: vcol }}>{hex(BigInt(main.obs.value ?? 0), 64)}</span></div>
            {twin && <div>{twin.routine}: returned <span style={{ color: VCOLOR[twin.v] }}>{hex(BigInt(twin.obs.value ?? 0), 64)}</span> · {twin.v}</div>}
            <div className="muted">values that existed during the read: {(main.exp.allowed ?? main.exp.values ?? []).map((v: any) => hex(BigInt(v), 64)).join(', ') || JSON.stringify(main.exp)}</div>
          </> : <span className="muted">Run it to see the returned value.</span>}
        </div> : <>
          {bar('Firmware', main, 'obs', isFail(main?.v ?? '') ? 'var(--coral)' : main?.v === 'OUT_OF_CONTRACT' ? 'var(--titanium)' : 'var(--mint)')}
          {bar('Oracle', main ?? preview, 'exp', 'var(--mint)')}
          {twin && bar('Correct code', twin, 'obs', isFail(twin.v) ? 'var(--coral)' : 'var(--mint)')}
          <div className="tbar axis" aria-hidden="true"><span /><div className="ticks">{[0, 1, 2, 3, 4, 5].map(k => <span key={k}>{Math.round(scaleMax * k / 5).toLocaleString('en-US')}</span>)}</div><span className="val" /></div>
          {said && <p style={{ margin: '10px 0 0', fontSize: 15 }}>{said.detail}</p>}
          <p className="muted" style={{ fontSize: 12, margin: '8px 0 0' }}>Solid bar: said “time is up” at its end. Striped bar: still waiting when the test stopped watching.</p>
        </>}
      </section>
    </div>
    <div className="foot">
      <button className="link" onClick={() => dis(inp.routine)}>Inspect ARM instructions ↗</button><span className="vsep" style={{ height: 18 }} />
      <button className="link" onClick={openLog}>View execution log ↗</button><span className="vsep" style={{ height: 18 }} />
      <button className="link" onClick={() => app.openFile('oracle.py', 'The independent oracle (harness/oracle.py)')}>Read the oracle ↗</button>
      <span className="muted" style={{ marginLeft: 'auto', fontSize: 13 }}>{r ? `${routineTitle(r)} · ${r.name}` : ''}</span>
    </div>
  </div>
}
