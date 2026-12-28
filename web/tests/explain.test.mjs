// Runs every recorded case through the wording shown on the Experiment page.
//   node --experimental-strip-types web/tests/explain.test.mjs
import { readFileSync } from 'node:fs'
import { explain, side, scaleOf } from '../frontend/src/explain.ts'
const dir = new URL('../frontend/public/replay/', import.meta.url)
let total = 0, bad = 0
const fail = (r, m) => { if (bad++ < 10) console.log('  FAIL', m, JSON.stringify(r)) }
for (const name of ['main', 'patched', 'realworld', 'onetick']) {
  const recs = JSON.parse(readFileSync(new URL(`run_${name}.json`, dir))).records
  const seen = {}
  for (const r of recs) {
    total++
    try {
      const x = explain(r), all = `${x.headline} ${x.lead} ${x.detail}`
      if (/NaN|undefined|null|Infinity/.test(all)) fail(r, 'broken text: ' + all)
      if (r.api === 'timeout') {
        const fired = r.obs.status === 'FIRED', due = r.exp.status === 'FIRED'
        const o = side(r, 'obs'), e = side(r, 'exp'), s = scaleOf([r])
        if (!fired && /firmware said “done”|Right on time|both say/.test(all)) fail(r, 'claims a firing that did not happen')
        if (r.v !== 'OUT_OF_CONTRACT' && fired && !all.includes('after ' + BigInt(r.obs.fired_after).toLocaleString('en-US')) && !/both say/.test(all)) fail(r, 'does not state when it fired')
        if ((o.state === 'fired') !== fired) fail(r, 'firmware bar wrong')
        if ((e.state === 'fired') !== due) fail(r, 'oracle bar wrong')
        if (!(o.until <= s && e.until <= s && Number.isFinite(s))) fail(r, 'bar outside the scale')
        if (r.v === 'FAIL_LATE' && !(o.at > e.at)) fail(r, 'late case not drawn later')
      }
      const k = `${r.v} · firmware ${r.obs.status ?? 'value'} · oracle ${r.exp.status ?? 'value'}`
      seen[k] = (seen[k] || 0) + 1
    } catch (err) { fail(r, 'crashed: ' + err.message) }
  }
  console.log(name, recs.length, 'cases'); for (const [k, v] of Object.entries(seen).sort()) console.log('   ', String(v).padStart(5), k)
}
console.log(bad ? `RESULT: FAIL (${bad} problems in ${total} cases)` : `RESULT: PASS (${total} cases, 0 problems)`)
process.exit(bad ? 1 : 0)
