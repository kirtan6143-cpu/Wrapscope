import { useEffect, useMemo, useState } from 'react'
import { API } from '../lib'

// Shows an original evidence file (or a live log fetched from the backend), unedited.
export default function Drawer({ file, title, live, text, highlight, onClose }:
  { file: string; title?: string; live?: boolean; text?: string; highlight?: string; onClose: () => void }) {
  const [body, setBody] = useState<string | null>(text ?? null)
  const [err, setErr] = useState('')
  const [q, setQ] = useState(highlight ?? '')
  useEffect(() => {
    if (text !== undefined) return
    const url = live ? `${API}/api/live-log/${encodeURIComponent(file)}` : `evidence/${encodeURIComponent(file)}`
    fetch(url).then(r => { if (!r.ok) throw new Error(`HTTP ${r.status}`); return r.text() })
      .then(t => setBody(t.length > 600_000 ? t.slice(0, 600_000) + '\n… (truncated in the viewer; download for the full file)' : t))
      .catch(e => setErr(String(e)))
  }, [file, live, text])
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose(); window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k) }, [onClose])
  const shown = useMemo(() => {
    if (!body) return null
    if (!q.trim()) return body
    const lines = body.split('\n').filter(l => l.toLowerCase().includes(q.toLowerCase()))
    return lines.length ? lines.join('\n') : '(no line contains “' + q + '”)'
  }, [body, q])
  return <>
    <div className="drawer-bg" onClick={onClose} />
    <aside className="drawer" role="dialog" aria-label={title || file}>
      <header>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontWeight: 600 }}>{title || 'Evidence file'}</div>
          <div className="mono muted" style={{ fontSize: 12, overflow: 'hidden', textOverflow: 'ellipsis' }}>{live ? 'results/' : 'results/ (copy) · '}{file}{live ? ' · fresh live log' : ''}</div>
        </div>
        <input className="small-in" style={{ width: 180 }} placeholder="Filter lines" value={q} onChange={e => setQ(e.target.value)} aria-label="Filter lines" />
        {!live && text === undefined && <a className="btn-o" href={`evidence/${encodeURIComponent(file)}`} download style={{ textDecoration: 'none', color: 'var(--ivory)' }}>Download</a>}
        <button className="btn-o" onClick={onClose} autoFocus>Close</button>
      </header>
      {err ? <pre style={{ color: 'var(--coral)' }}>Could not open this file: {err}</pre> : <pre>{shown ?? 'Loading…'}</pre>}
    </aside>
  </>
}
