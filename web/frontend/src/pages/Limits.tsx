const ROWS: [string, string][] = [
  ['Compiled ARM routines running on an emulated Cortex-M3 (QEMU)', 'Measurements on a physical board'],
  ['Seven planted faults and three correct references', 'Finding every possible fault'],
  ['Seven routines ported verbatim from TinyUSB, Arduino and Marlin', 'Whole production firmware images'],
  ['One recognised Thumb-2 repair pattern (WrapFix)', 'Repairing arbitrary firmware'],
  ['A virtual timer peripheral modelled in C inside QEMU', 'Fabricated silicon, power or area'],
  ['Thousands of chosen and random cases with recorded logs', 'A mathematical proof of correctness']
]
const NOTES = [
  'QEMU checks what the instructions do, not how long they take. Times shown are host times on a laptop, not processor timing.',
  'The oracle is only as right as the specification it was written from. Agreement in 20,000 cross-checks is evidence, not proof.',
  'Testing covers the cases we ran. Zero mismatches means none were seen, not that none exist.',
  'The 3D and 2D boards are teaching models of the emulated system. GDB and the oracle run on the host laptop.',
  'The real-world results come from functions copied out of those projects, tested on their own.',
  'The research paper is a six-page draft. It has not been published.'
]
export default function Limits() {
  return <div className="page" style={{ maxWidth: 1180 }}>
    <div className="kicker">Limits / what this does not show</div>
    <h1 className="big" style={{ fontSize: 'clamp(44px,4.4vw,66px)' }}>{'What we tested.\nWhat we did not.'}</h1>
    <p className="lead">Knowing where the evidence stops is part of the result.</p>
    <table className="t" style={{ fontSize: 16 }} data-tour="limits">
      <thead><tr><th style={{ width: '50%' }}>Evaluated</th><th>Outside this project</th></tr></thead>
      <tbody>{ROWS.map(([a, b]) => <tr key={a}><td><span style={{ color: 'var(--mint)' }}>✓</span> {a}</td><td className="dim"><span style={{ color: 'var(--titanium)' }}>—</span> {b}</td></tr>)}</tbody>
    </table>
    <div className="g g11" style={{ marginTop: 28 }}>
      {NOTES.map(n => <div key={n} className="card" style={{ fontSize: 15 }}>{n}</div>)}
    </div>
  </div>
}
