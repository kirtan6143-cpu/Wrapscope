// Data, types and exact arithmetic shared by every page.
// 64-bit values travel as decimal strings and are handled with BigInt.

export type Verdict = 'PASS' | 'FAIL_EARLY' | 'FAIL_LATE' | 'FAIL_HANG' | 'FAIL_TORN' | 'OUT_OF_CONTRACT'
export interface Routine { id: number; name: string; api: 'timeout' | 'read64'; width: number; dir: 'up' | 'down'; correct: boolean; bug: string | null; realworld?: string; twin?: string; expect_fail?: string[] }
export interface Rec {
  id: number; rid: number; routine: string; api: string
  in: Record<string, any>; obs: Record<string, any>; exp: Record<string, any>; v: Verdict
}
export interface Run {
  label: string; note: string; file: string; files: string[]; cases: number
  counts_recalculated: Record<string, number>
  meta: { tag?: string; stamp?: string; elf_sha256?: string; git_commit?: string; cases?: number; seconds?: number; tools?: Record<string, string>; counts?: Record<string, number> }
  records: Rec[]
}
export type Source = 'LIVE' | 'RECORDED' | 'DERIVED'
export interface Health { backend: boolean; qemu: string | null; gdb: string | null; elf: { sha256: string; size: number } | null; ready: boolean; busy: boolean }

const cache: Record<string, Promise<any>> = {}
export function load<T = any>(name: string): Promise<T> {
  if (!cache[name]) cache[name] = fetch(`replay/${name}.json`).then(r => { if (!r.ok) throw new Error(name); return r.json() })
  return cache[name]
}

// The backend is optional. In replay mode (GitHub Pages, a plain folder) it is simply absent.
export const API = (import.meta as any).env?.DEV ? 'http://127.0.0.1:8765' : ''
export async function health(): Promise<Health | null> {
  try {
    const r = await fetch(`${API}/api/health`, { cache: 'no-store' })
    if (!r.ok) return null
    const j = await r.json()
    return j && j.backend ? j : null
  } catch { return null }
}
export async function runLive(body: object): Promise<any> {
  const r = await fetch(`${API}/api/run`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
  const j = await r.json().catch(() => ({ ok: false, error: `HTTP ${r.status}` }))
  if (!r.ok || !j.ok) throw new Error(j.error || `HTTP ${r.status}`)
  return j
}

// The six-page manuscript uses the repository identifier B8.
export function bugLabel(r?: Routine | null): string {
  if (!r) return ''
  if (r.realworld) return 'Real-world code'
  if (!r.bug) return r.correct ? 'Correct' : ''
  return r.bug
}
export const BUG_TITLE: Record<string, string> = {
  B1: 'Absolute deadline', B2: 'Equality deadline', B3: 'Signed compare', B4: 'Missing 16-bit mask',
  B5: 'Wrong direction', B6: 'Torn 64-bit read', B8: 'Off by one'
}
export const REAL_TITLE: Record<string, string> = {
  tinyusb_delay_2019: 'TinyUSB delay · before fix', tinyusb_delay_fix1: 'TinyUSB delay · first fix 73c7db3',
  tinyusb_delay_fix2: 'TinyUSB delay · final fix ce6976f', renesas_wire_2023: 'Arduino Renesas Wire · before fix',
  renesas_wire_fixed: 'Arduino Renesas Wire · fix 8c7071f', marlin_elapsed_when: 'Marlin · 2-argument form',
  marlin_elapsed_interval: 'Marlin · 3-argument form'
}
export function routineTitle(r?: Routine | null): string {
  if (!r) return ''
  if (REAL_TITLE[r.name]) return REAL_TITLE[r.name]
  if (r.bug) return `${bugLabel(r)} · ${BUG_TITLE[r.bug] ?? ''}`
  return `Correct · ${r.width}-bit ${r.dir}${r.twin ? ' (assembly)' : ''}`
}

export const hex = (v: bigint, width: number) => '0x' + v.toString(16).toUpperCase().padStart(Math.ceil(width / 4), '0')
export const fmt = (n: number | bigint) => typeof n === 'bigint' ? n.toLocaleString('en-US') : n.toLocaleString('en-US')
export function parseBig(s: string): bigint | null {
  const t = s.trim().replace(/_/g, '')
  if (!/^(0x[0-9a-fA-F]+|\d+)$/.test(t)) return null
  try { return BigInt(t) } catch { return null }
}

// Port of harness/oracle.py expected_timeout. Used only for the DERIVED preview;
// every verdict shown as LIVE or RECORDED comes from the Python oracle itself.
export function oracleTimeout(width: number, timeout: bigint, step: bigint, budget: bigint): { status: string; fired_after: bigint | null } {
  const P = 1n << BigInt(width)
  const first = ((timeout + step - 1n) / step) * step
  if (first >= P) return { status: 'OUT_OF_CONTRACT', fired_after: null }
  if (first > budget) return { status: 'HANG', fired_after: null }
  return { status: 'FIRED', fired_after: first }
}

export interface Inputs { recordFile?: string; recordId?: number; routine: string; origin: string; timeout: string; poll_step: string; max_ticks: string; origin64: string; inject: boolean }
export function sameInput(rec: Rec, i: Inputs): boolean {
  if (rec.routine !== i.routine) return false
  if (rec.api === 'read64') return String(rec.in.origin64) === parseBig(i.origin64)?.toString() && rec.in.inject === i.inject
  const b = (s: string) => { const v = parseBig(s); return v === null ? '' : v.toString() }
  return String(rec.in.origin) === b(i.origin) && String(rec.in.timeout) === b(i.timeout) &&
    String(rec.in.poll_step) === b(i.poll_step) && String(rec.in.max_ticks) === b(i.max_ticks)
}

export const VCOLOR: Record<string, string> = {
  PASS: 'var(--mint)', FAIL_EARLY: 'var(--coral)', FAIL_LATE: 'var(--coral)', FAIL_HANG: 'var(--coral)',
  FAIL_TORN: 'var(--coral)', OUT_OF_CONTRACT: 'var(--titanium)'
}
export const VTEXT: Record<string, string> = {
  PASS: 'Agrees with the specification', FAIL_EARLY: 'Fired before the time was up', FAIL_LATE: 'Fired after the time was up',
  FAIL_HANG: 'Should have fired, never did within the budget', FAIL_TORN: 'Returned a 64-bit value that never existed',
  OUT_OF_CONTRACT: 'Outside what the specification judges'
}
export const isFail = (v: string) => v.startsWith('FAIL')

// Ticks until the counter wraps, from the start value: used to group campaign cases.
export function wrapDistance(rec: Rec, routines: Record<string, Routine>): bigint {
  const r = routines[rec.routine]
  if (rec.api === 'read64') return (1n << 64n) - BigInt(rec.in.origin64)
  const o = BigInt(rec.in.origin)
  return r.dir === 'up' ? (1n << BigInt(r.width)) - o : o + 1n
}
export const BUCKETS: { label: string; hi: bigint }[] = [
  { label: '1', hi: 1n }, { label: '2–16', hi: 16n }, { label: '17–1,024', hi: 1024n },
  { label: '1,025–65,536', hi: 65536n }, { label: '> 65,536', hi: 1n << 65n }
]
export const bucketOf = (d: bigint) => BUCKETS.findIndex(b => d <= b.hi)
