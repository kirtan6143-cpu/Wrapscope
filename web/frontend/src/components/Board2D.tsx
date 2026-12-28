// Top-down technical view of the same conceptual model, with the signal path drawn.
import type { Part } from './Board3D'

const C = 'var(--copper)', A = 'var(--amber)'
export default function Board2D({ selected, onSelect, carry, deadline, running }:
  { selected: Part | null; onSelect: (p: Part | null) => void; carry: string; deadline: string; running: boolean }) {
  const hit = (p: Part) => ({ onClick: (e: any) => { e.stopPropagation(); onSelect(selected === p ? null : p) }, style: { cursor: 'pointer' }, role: 'button', tabIndex: 0,
    onKeyDown: (e: any) => (e.key === 'Enter' || e.key === ' ') && onSelect(selected === p ? null : p), 'aria-label': p })
  const sel = (p: Part) => selected === p ? A : C
  const traces: string[] = []
  for (let k = 0; k < 8; k++) traces.push(`M330 ${185 + k * 22} h-40 l-30 ${-10 + k * 3} h-70`)
  for (let k = 0; k < 9; k++) traces.push(`M${385 + k * 22} 150 v-40 l-25 -20 v-35`)
  for (let k = 0; k < 9; k++) traces.push(`M${385 + k * 22} 385 v40 l20 20 v30`)
  for (let k = 0; k < 7; k++) traces.push(`M555 ${190 + k * 24} h60 l25 -15 h50`)
  return (
    <svg viewBox="0 0 900 560" width="100%" height="100%" onClick={() => onSelect(null)} role="img"
      aria-label="Top view: RAM holds the mailbox and the counter variable; the processor reads them; the host connects through GDB">
      <rect x="70" y="40" width="700" height="450" rx="26" fill="#121519" stroke={C} strokeWidth="2.5" />
      {[[100, 70], [740, 70], [100, 460], [740, 460]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r="12" fill="none" stroke={C} strokeWidth="3" />)}
      <g fill="none" stroke={C} strokeWidth="1.6" opacity=".75">{traces.map((d, i) => <path key={i} d={d} />)}</g>
      <g fill="none" stroke={C} strokeWidth="1.5" opacity=".6">
        {[[130, 90, 60, 26], [610, 80, 70, 50], [640, 300, 60, 40], [470, 440, 60, 28], [150, 420, 50, 22], [660, 390, 36, 50]].map(([x, y, w, h], i) => <rect key={i} x={x} y={y} width={w} height={h} rx="3" />)}
      </g>
      {/* RAM packages */}
      <g {...hit('ram')}>
        {[0, 1, 2, 3].map(i => <g key={i}>
          <rect x="150" y={165 + i * 62} width="90" height="42" rx="3" fill="#15181c" stroke={i === 0 ? sel('counter') : sel('ram')} strokeWidth="2" />
          {[0, 1, 2, 3].map(j => <g key={j}><line x1="140" x2="150" y1={172 + i * 62 + j * 9} y2={172 + i * 62 + j * 9} stroke={C} strokeWidth="2" /><line x1="240" x2="250" y1={172 + i * 62 + j * 9} y2={172 + i * 62 + j * 9} stroke={C} strokeWidth="2" /></g>)}
        </g>)}
      </g>
      <rect x="150" y="165" width="90" height="42" fill="transparent" {...hit('counter')} />
      {/* processor */}
      <g {...hit('cpu')}>
        <rect x="330" y="150" width="225" height="235" rx="10" fill="#0f1114" stroke={sel('cpu')} strokeWidth="3" />
        {Array.from({ length: 16 }, (_, i) => <g key={i}>
          <rect x={344 + i * 12.5} y="138" width="6" height="12" fill={C} /><rect x={344 + i * 12.5} y="385" width="6" height="12" fill={C} />
          <rect x="318" y={164 + i * 12.8} width="12" height="6" fill={C} /><rect x="555" y={164 + i * 12.8} width="12" height="6" fill={C} />
        </g>)}
        <text x="442" y="275" textAnchor="middle" fill="var(--ivory)" style={{ font: '700 30px var(--display)' }}>CORTEX-M3</text>
        <text x="442" y="300" textAnchor="middle" fill="var(--titanium)" style={{ font: '13px var(--mono)' }}>emulated by QEMU</text>
        <rect x="380" y="320" width="125" height="40" rx="4" fill="none" stroke={A} strokeDasharray="4 3" />
        <text x="442" y="345" textAnchor="middle" fill={A} style={{ font: '600 13px var(--mono)' }}>ALU · carry {carry}</text>
      </g>
      {/* signal path: mailbox -> processor */}
      <path d="M250 186 h40 l30 30 h10" fill="none" stroke={A} strokeWidth="5" strokeLinecap="round" className={running ? 'pulse' : ''} />
      <circle cx="250" cy="186" r="6" fill={A} /><circle cx="330" cy="216" r="6" fill={A} />
      {/* host side, outside the board */}
      <g {...hit('link')}>
        <rect x="790" y="210" width="96" height="120" rx="8" fill="#15181c" stroke={sel('link')} strokeWidth="2" strokeDasharray="5 4" />
        <text x="838" y="238" textAnchor="middle" fill="var(--ivory)" style={{ font: '600 13px var(--sans)' }}>Host</text>
        <text x="838" y="262" textAnchor="middle" fill="var(--titanium)" style={{ font: '12px var(--mono)' }}>GDB driver</text>
        <text x="838" y="282" textAnchor="middle" fill="var(--titanium)" style={{ font: '12px var(--mono)' }}>oracle.py</text>
        <text x="838" y="302" textAnchor="middle" fill="var(--titanium)" style={{ font: '12px var(--mono)' }}>(Python)</text>
      </g>
      <path d="M770 270 h20" stroke="var(--titanium)" strokeWidth="2" strokeDasharray="4 3" />
      {/* callouts */}
      <g style={{ font: '500 15px var(--mono)' }} fill="var(--ivory)">
        <line x1="195" y1="165" x2="195" y2="22" stroke="var(--ivory2)" /><line x1="195" y1="22" x2="330" y2="22" stroke="var(--ivory2)" />
        <text x="205" y="16">RAM mailbox · ws_counter</text>
        <line x1="442" y1="385" x2="442" y2="528" stroke="var(--ivory2)" /><line x1="442" y1="528" x2="760" y2="528" stroke="var(--ivory2)" />
        <text x="560" y="520">Deadline {deadline}</text>
      </g>
      <style>{`.pulse{animation:p 0.5s ease-in-out infinite alternate}@keyframes p{from{opacity:.5}to{opacity:1}}`}</style>
    </svg>
  )
}
