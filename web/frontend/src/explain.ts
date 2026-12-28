// All wording about a result lives here, as pure functions of one record, so that every
// recorded case can be run through it in a test (web/tests/explain.test.mjs).
// Note: a HANG observation carries fired_after = the last tick at which it was checked.
// That is NOT a firing time and must never be described as one.
export interface R { routine: string; api: string; in: Record<string, any>; obs: Record<string, any>; exp: Record<string, any>; v: string }

const n = (x: any) => BigInt(x).toLocaleString('en-US')
const ticks = (x: any) => `${n(x)} tick${BigInt(x) === 1n ? '' : 's'}`
const B1 = 'up32_b1_deadline'
const isDefault = (r: R, origin: string) => r.routine === B1 && String(r.in.origin) === origin && String(r.in.timeout) === '500' && String(r.in.poll_step) === '1'

export function explain(r: R): { headline: string; lead: string; detail: string } {
  if (r.api === 'read64') return r.v === 'PASS'
    ? { headline: 'One clean read.', lead: 'The value returned really existed during the read.', detail: 'The returned value is one the counter actually held while it was being read.' }
    : { headline: 'Two halves.\nOne wrong time.', lead: 'The low word rolled over between the two half-reads.', detail: 'The two halves came from different moments, so together they form a time that never existed.' }
  const T = r.in.timeout, M = r.in.max_ticks
  const fired = r.obs.status === 'FIRED', f = r.obs.fired_after
  const due = r.exp.status === 'FIRED', e = r.exp.fired_after
  switch (r.v) {
    case 'FAIL_EARLY':
      if (due) {
        const lost = BigInt(e) - BigInt(f)
        return isDefault(r, '4294966796')
          ? { headline: 'One tick.\n500 ticks lost.', lead: 'Move the start back one tick. Will the timer still fire early?', detail: 'The firmware said “done” after 0 ticks. The specification says 500 ticks.' }
          : { headline: `Too early.\n${ticks(lost)} lost.`, lead: 'It said “done” before the time was up.', detail: `The firmware said “done” after ${ticks(f)}. The specification says ${ticks(e)}.` }
      }
      return { headline: 'Too early.\nTime was not up.', lead: 'It said “done” when it should still have been waiting.', detail: `The firmware said “done” after ${ticks(f)}. The wait was ${ticks(T)}, so within the ${ticks(M)} watched here it should not have fired at all.` }
    case 'FAIL_LATE':
      return { headline: `Too late.\n${ticks(BigInt(f) - BigInt(e))} over.`, lead: 'It said “done” after the time was already up.', detail: `The firmware said “done” after ${ticks(f)}. The specification says ${ticks(e)}.` }
    case 'FAIL_HANG':
      return { headline: 'Time was up.\nIt never noticed.', lead: 'It should have fired, and it kept waiting.', detail: `It should have fired after ${ticks(e)}. It was still waiting at the last check, after ${ticks(f)}.` }
    case 'OUT_OF_CONTRACT':
      return { headline: 'Too long for\nthis counter.', lead: `A ${r.in.width_bits}-bit counter cannot measure this wait, so no routine is judged on it.`, detail: `The first check at or after ${ticks(T)} would come a full counter period later or more, so this case is not judged.` }
    case 'PASS':
      if (fired && due) return isDefault(r, '4294966795')
        ? { headline: 'One tick earlier.\nIt waits all 500.', lead: 'Now move it forward one tick and run again.', detail: 'The firmware and the specification both say 500 ticks.' }
        : { headline: `Right on time.\n${ticks(f)}.`, lead: 'The firmware agrees with the specification.', detail: `The firmware and the specification both say ${ticks(f)}.` }
      return { headline: 'Still waiting.\nThat is correct.', lead: 'The test stopped watching before the time was up.', detail: `The wait was ${ticks(T)} and the test watched for ${ticks(M)}. Not firing in that window is the right answer.` }
  }
  return { headline: 'No verdict.', lead: 'This run did not produce a verdict.', detail: `The launcher reported ${r.v}.` }
}

export interface Bar { text: string; at: number | null; until: number; state: 'fired' | 'waiting' | 'none' }
// One side of the timing comparison. "until" is how far the wait is known to have lasted.
export function side(r: R, which: 'obs' | 'exp'): Bar {
  const d = r[which]
  if (d.status === 'FIRED') return { text: ticks(d.fired_after), at: Number(d.fired_after), until: Number(d.fired_after), state: 'fired' }
  if (d.status === 'HANG') return { text: 'still waiting', at: null, until: Number(which === 'obs' ? d.fired_after : r.in.max_ticks), state: 'waiting' }
  return { text: 'not judged', at: null, until: 0, state: 'none' }
}
export function scaleOf(rs: R[]): number {
  return Math.max(1, ...rs.flatMap(r => [side(r, 'obs').until, side(r, 'exp').until]))
}
