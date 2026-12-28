import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { health, Health, Inputs } from './lib'
import Experiment from './pages/Experiment'
import Campaign from './pages/Campaign'
import WrapFix from './pages/WrapFix'
import ChronoCore from './pages/ChronoCore'
import Evidence from './pages/Evidence'
import Limits from './pages/Limits'
import Drawer from './components/Drawer'
import Guard from './components/Guard'
import Tour from './components/Tour'

export type Page = 'experiment' | 'campaign' | 'wrapfix' | 'chronocore' | 'evidence' | 'limits'
export type Mode = 'LIVE' | 'RUNNING' | 'REPLAY' | 'DISCONNECTED' | 'ERROR'

interface Ctx {
  go: (p: Page) => void
  openFile: (file: string, title?: string, opts?: { live?: boolean; text?: string; highlight?: string }) => void
  openCase: (i: Partial<Inputs>) => void
  mode: Mode; setMode: (m: Mode) => void; hp: Health | null; recheck: () => Promise<Health | null>
  pending: Partial<Inputs> | null; clearPending: () => void
}
export const AppCtx = createContext<Ctx>(null as any)
export const useApp = () => useContext(AppCtx)

export function Logo() {
  return <svg width="38" height="22" viewBox="0 0 38 22" aria-hidden="true"><path d="M1 18h8V4h9v14h9V4h10" fill="none" stroke="var(--copper)" strokeWidth="3" strokeLinejoin="miter" /></svg>
}

const MODE_STYLE: Record<Mode, [string, string]> = {
  LIVE: ['var(--mint)', 'LIVE · QEMU connected'], RUNNING: ['var(--amber)', 'RUNNING on QEMU'],
  REPLAY: ['var(--cyan)', 'REPLAY · recorded runs'], DISCONNECTED: ['var(--coral)', 'DISCONNECTED · backend lost'],
  ERROR: ['var(--coral)', 'ERROR · last run failed']
}

export default function App() {
  const [page, setPage] = useState<Page>('experiment')
  const [hp, setHp] = useState<Health | null>(null)
  const [mode, setMode] = useState<Mode>('REPLAY')
  const [file, setFile] = useState<null | { file: string; title?: string; live?: boolean; text?: string; highlight?: string }>(null)
  const [pending, setPending] = useState<Partial<Inputs> | null>(null)
  const [tour, setTour] = useState<null | boolean>(null)   // true = 3-minute path, false = 10-minute path

  const recheck = useCallback(async () => {
    const h = await health()
    setHp(h)
    setMode(m => (m === 'RUNNING' ? m : h && h.ready ? (m === 'ERROR' ? m : 'LIVE') : (m === 'LIVE' ? 'DISCONNECTED' : m === 'DISCONNECTED' ? m : 'REPLAY')))
    return h
  }, [])
  useEffect(() => { recheck(); const t = setInterval(recheck, 8000); return () => clearInterval(t) }, [recheck])

  const ctx = useMemo<Ctx>(() => ({
    go: p => setPage(old => { if (old !== p) window.scrollTo(0, 0); return p }),
    openFile: (f, title, o) => setFile({ file: f, title, ...o }),
    openCase: i => { setPending(i); setPage('experiment'); window.scrollTo(0, 0) },
    mode, setMode, hp, recheck, pending, clearPending: () => setPending(null)
  }), [mode, hp, recheck, pending])

  const [c, label] = MODE_STYLE[mode]
  const nav: [Page, string][] = [['experiment', 'Experiment'], ['campaign', 'Campaign'], ['wrapfix', 'WrapFix'], ['chronocore', 'ChronoCore']]
  return (
    <AppCtx.Provider value={ctx}>
      <header className="hdr">
        <button className="logo" onClick={() => ctx.go('experiment')} aria-label="WrapScope home"><Logo /> WrapScope</button>
        <span className="vsep" />
        <nav className="nav" aria-label="Main">
          {nav.map(([p, l]) => <button key={p} aria-current={page === p ? 'page' : undefined} onClick={() => ctx.go(p)}>{l}</button>)}
        </nav>
        <div className="hdr-right">
          <span className="pill" title={hp ? `QEMU: ${hp.qemu}\nGDB: ${hp.gdb}\nELF sha256: ${hp.elf?.sha256}` : 'No backend: showing recorded runs only'} role="status">
            <i style={{ background: c }} />{label}
          </span>
          <button className="btn-o" aria-pressed={tour !== null} onClick={() => setTour(t => t === null ? true : null)}>Guided tour</button>
          <button className="btn-o" aria-current={page === 'evidence' ? 'page' : undefined} onClick={() => ctx.go('evidence')}>Evidence ↗</button>
          <button className="btn-o" aria-current={page === 'limits' ? 'page' : undefined} onClick={() => ctx.go('limits')}>Limits</button>
        </div>
      </header>
      <main><Guard key={page} name={page}>
        {page === 'experiment' && <Experiment />}
        {page === 'campaign' && <Campaign />}
        {page === 'wrapfix' && <WrapFix />}
        {page === 'chronocore' && <ChronoCore />}
        {page === 'evidence' && <Evidence />}
        {page === 'limits' && <Limits />}
      </Guard></main>
      {tour !== null && <Tour short={tour} onLength={setTour} onExit={() => setTour(null)} />}
      {file && <Drawer {...file} onClose={() => setFile(null)} />}
    </AppCtx.Provider>
  )
}
