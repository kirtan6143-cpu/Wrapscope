// Procedural, conceptual 3D model of the emulated target (QEMU mps2-an385).
// Nothing here is a measured or fabricated board: it is labelled "QEMU · conceptual model".
import { ThreeEvent, useFrame } from '@react-three/fiber'
import { RoundedBox } from '@react-three/drei'
import { useMemo, useRef } from 'react'
import * as THREE from 'three'
import { canvasTex, COL, Item, Leader, Many, rng, Studio } from './three'

export type Part = 'cpu' | 'ram' | 'counter' | 'link'
const BW = 10, BD = 6.6, CX = 0.75                          // board width, depth, processor x
const RAMZ = [-1.95, -0.95, 0.05, 1.05], RAMX = -3.15

// Board artwork: solder mask, copper buses, vias. Drawn once; metalness follows the copper.
function boardArt(metal: boolean) {
  return canvasTex((g, w, h) => {
    const S = w / BW, X = (x: number) => (x + BW / 2) * S, Y = (z: number) => (z + BD / 2) * S
    g.fillStyle = metal ? '#1a1a1a' : '#191b1f'; g.fillRect(0, 0, w, h)
    const r = rng(11)
    if (!metal) for (let i = 0; i < 9000; i++) { g.fillStyle = `rgba(255,255,255,${r() * 0.035})`; g.fillRect(r() * w, r() * h, 2, 2) }
    const cu = (a = 1) => metal ? `rgba(255,255,255,${a})` : `rgba(206,128,72,${a})`
    const path = (pts: [number, number][], wd: number, a = 1) => { g.strokeStyle = cu(a); g.lineWidth = wd * S; g.lineJoin = 'round'; g.lineCap = 'round'; g.beginPath(); pts.forEach(([x, z], i) => i ? g.lineTo(X(x), Y(z)) : g.moveTo(X(x), Y(z))); g.stroke() }
    const via = (x: number, z: number, d = 0.045) => { g.fillStyle = cu(1); g.beginPath(); g.arc(X(x), Y(z), d * S, 0, 7); g.fill(); g.fillStyle = metal ? '#000' : '#0a0b0d'; g.beginPath(); g.arc(X(x), Y(z), d * .45 * S, 0, 7); g.fill() }
    // memory bus: every RAM package fans into the processor
    RAMZ.forEach((z, k) => { for (let i = 0; i < 7; i++) { const a = z - .3 + i * .1, b = -1.12 + k * .57 + i * .078; path([[RAMX + .6, a], [-1.75 + i * .055 * (k < 2 ? 1 : -1), a], [-1.2 + i * .055 * (k < 2 ? 1 : -1), b], [CX - 1.3, b]], .026, .95) } })
    // right-hand buses to the two controllers, front and back edge fans
    for (let i = 0; i < 10; i++) { const a = -1.1 + i * .078; path([[CX + 1.3, a], [2.75 - i * .05, a], [3.15 - i * .05, a - .62], [3.7, a - .62]], .026, .9) }
    for (let i = 0; i < 10; i++) { const a = .35 + i * .078; path([[CX + 1.3, a], [2.5 + i * .05, a], [2.9 + i * .05, a + .5], [3.7, a + .5]], .026, .9) }
    for (let i = 0; i < 13; i++) { const x = CX - 1 + i * .165; path([[x, 1.3], [x, 1.75 + (i % 4) * .05], [x - .55, 2.3 + (i % 4) * .05], [x - .55, 2.95]], .024, .85); via(x - .55, 2.97) }
    for (let i = 0; i < 13; i++) { const x = CX - 1 + i * .165; path([[x, -1.3], [x, -1.8], [x + .5, -2.3], [x + .5, -2.95]], .024, .85); via(x + .5, -2.97) }
    for (let i = 0; i < 170; i++) { const x = (r() - .5) * 9.4, z = (r() - .5) * 6; if (Math.abs(x - CX) < 1.5 && Math.abs(z) < 1.5) continue; via(x, z, .022 + r() * .016) }
    // power edge and mounting pads
    g.strokeStyle = cu(.55); g.lineWidth = .03 * S; g.strokeRect(X(-BW / 2 + .16), Y(-BD / 2 + .16), (BW - .32) * S, (BD - .32) * S)
    if (!metal) { g.fillStyle = 'rgba(245,242,234,.6)'; g.font = `500 ${.15 * S}px "IBM Plex Mono", monospace`
      g.fillText('RAM', X(RAMX - .2), Y(-2.42)); g.fillText('CONCEPTUAL MODEL', X(-4.1), Y(3.0)); g.fillText('GDB', X(4.05), Y(2.72)) }
  }, 2560, Math.round(2560 * BD / BW), !metal)
}
function useTex() {
  return useMemo(() => {
    const lid = canvasTex((g, w, h) => {
      g.fillStyle = '#b4b9c0'; g.fillRect(0, 0, w, h)
      const r = rng(3)
      for (let i = 0; i < 2600; i++) { g.strokeStyle = r() > .5 ? `rgba(255,255,255,${r() * .13})` : `rgba(40,44,50,${r() * .13})`; const y = r() * h, x = r() * w * .6; g.lineWidth = .6 + r(); g.beginPath(); g.moveTo(x, y); g.lineTo(x + w * (.25 + r() * .6), y); g.stroke() }
      g.textAlign = 'center'; g.font = '700 132px "Inter Tight", Inter, sans-serif'
      g.fillStyle = 'rgba(255,255,255,.55)'; g.fillText('CORTEX-M3', w / 2 + 2, h / 2 + 43); g.fillStyle = '#17191d'; g.fillText('CORTEX-M3', w / 2, h / 2 + 40)
      g.font = '500 40px "IBM Plex Mono", monospace'; g.fillStyle = '#2b2f35'; g.fillText('emulated by QEMU', w / 2, h / 2 + 112)
    }, 1024, 1024)
    const die = canvasTex((g, w, h) => {
      g.fillStyle = '#4a2f1c'; g.fillRect(0, 0, w, h); const r = rng(21)
      const cells = (x: number, y: number, a: number, b: number, d: number) => {
        if (d === 0 || (d < 3 && r() < .22)) { g.fillStyle = `hsl(${20 + r() * 16},${48 + r() * 24}%,${20 + r() * 32}%)`; g.fillRect(x + 2, y + 2, a - 4, b - 4)
          g.strokeStyle = 'rgba(255,205,150,.35)'; g.lineWidth = 1; const st = 6 + r() * 10; if (r() > .5) for (let i = x + 4; i < x + a - 4; i += st) { g.beginPath(); g.moveTo(i, y + 3); g.lineTo(i, y + b - 3); g.stroke() } else for (let j = y + 4; j < y + b - 4; j += st) { g.beginPath(); g.moveTo(x + 3, j); g.lineTo(x + a - 3, j); g.stroke() } return }
        const k = .35 + r() * .3; if (a > b) { cells(x, y, a * k, b, d - 1); cells(x + a * k, y, a * (1 - k), b, d - 1) } else { cells(x, y, a, b * k, d - 1); cells(x, y + b * k, a, b * (1 - k), d - 1) }
      }
      cells(30, 30, w - 60, h - 60, 6); g.strokeStyle = '#e8b684'; g.lineWidth = 6; g.strokeRect(14, 14, w - 28, h - 28)
      g.fillStyle = '#f0c68f'; for (let i = 24; i < w - 24; i += 26) { g.fillRect(i, 4, 14, 14); g.fillRect(i, h - 18, 14, 14); g.fillRect(4, i, 14, 14); g.fillRect(w - 18, i, 14, 14) }
    }, 1024, 1024)
    return { lid, die, art: boardArt(false), metal: boardArt(true) }
  }, [])
}
function useMats() {
  return useMemo(() => ({
    box: new THREE.BoxGeometry(1, 1, 1), cyl: new THREE.CylinderGeometry(.5, .5, 1, 10), can: new THREE.CylinderGeometry(.5, .5, 1, 28),
    gold: new THREE.MeshStandardMaterial({ color: COL.gold, metalness: 1, roughness: .24 }), tin: new THREE.MeshStandardMaterial({ color: '#d5d9de', metalness: 1, roughness: .32 }),
    epoxy: new THREE.MeshStandardMaterial({ color: '#17181b', roughness: .5, metalness: .15 }), cap: new THREE.MeshStandardMaterial({ color: '#a9835c', roughness: .55 }), res: new THREE.MeshStandardMaterial({ color: '#0f1012', roughness: .4 })
  }), [])
}
const legs = (x: number, z: number, w: number, d: number, n: number): Item[] => Array.from({ length: n }, (_, i) => { const px = x - w / 2 + (i + .5) * w / n; return [{ p: [px, .11, z - d / 2 - .05] as any, s: [w / n * .5, .04, .16] as any }, { p: [px, .11, z + d / 2 + .05] as any, s: [w / n * .5, .04, .16] as any }] }).flat()

function Scene({ selected, onSelect, running, open }: { selected: Part | null; onSelect: (p: Part | null) => void; running: boolean; open: boolean }) {
  const t = useTex(), m = useMats()
  const sig = useRef<THREE.MeshStandardMaterial>(null!), lid = useRef<THREE.Group>(null!), die = useRef<THREE.Group>(null!), glass = useRef<THREE.Group>(null!)
  useFrame(({ clock, invalidate }, dt) => {
    if (sig.current) sig.current.emissiveIntensity = running ? 2.2 + Math.sin(clock.elapsedTime * 10) * 1.6 : 1.8
    let moving = false
    for (const [g, a, b] of [[lid, 1.98, .5], [die, 1.28, .36], [glass, .82, .28]] as const) {
      const to = open ? a : b, y = g.current.position.y, n = Math.abs(to - y) < .004 ? to : y + (to - y) * Math.min(1, dt * 7)
      if (n !== y) { g.current.position.y = n; moving = moving || n !== to }
    }
    if (moving) invalidate()
  })
  const pick = (p: Part) => (e: ThreeEvent<MouseEvent>) => { if (e.delta > 4) return; e.stopPropagation(); onSelect(selected === p ? null : p) }
  const over = { onPointerOver: () => { document.body.style.cursor = 'pointer' }, onPointerOut: () => { document.body.style.cursor = '' } }
  const parts = useMemo(() => {
    const ram: Item[] = RAMZ.flatMap(z => legs(RAMX, z, 1.15, .6, 10))
    const ics: { x: number; z: number; w: number; d: number }[] = [{ x: 4.05, z: -1.35, w: .8, d: .8 }, { x: 4.05, z: 1.2, w: .8, d: .7 }, { x: 2.75, z: -2.45, w: .62, d: .46 }, { x: -1.35, z: -2.5, w: .7, d: .5 }, { x: -1.7, z: 2.55, w: .62, d: .46 }, { x: 2.35, z: 2.55, w: .7, d: .46 }]
    const icLegs = ics.flatMap(i => legs(i.x, i.z, i.w, i.d, 7))
    const spots: [number, number, number][] = []; const r = rng(77)
    for (const [x0, z0, nx, nz, rot] of [[-4.35, -1.9, 1, 9, 0], [-2.2, 1.85, 1, 5, 0], [3.0, -.35, 4, 2, 1], [2.95, 1.75, 4, 2, 0], [-.6, 2.62, 6, 1, 1], [.4, -2.62, 7, 1, 1], [3.1, -2.2, 6, 2, 1], [-4.2, 2.2, 6, 2, 1], [-3.9, -2.75, 6, 1, 0], [4.5, -.35, 1, 5, 0]] as const)
      for (let i = 0; i < nx; i++) for (let j = 0; j < nz; j++) spots.push([x0 + i * .26, z0 + j * .34, rot ? Math.PI / 2 : 0])
    const caps: Item[] = [], res: Item[] = [], ends: Item[] = []
    spots.forEach(([x, z, rot], i) => { const cap = r() > .45, L = cap ? .17 : .15, H = cap ? .085 : .045; (cap ? caps : res).push({ p: [x, .085 + H / 2, z], r: rot, s: [L, H, .095] })
      for (const k of [-1, 1]) ends.push({ p: [x + Math.cos(rot) * k * L * .42, .087 + H / 2, z - Math.sin(rot) * k * L * .42], r: rot, s: [L * .26, H + .006, .1] }) })
    const pins: Item[] = []; for (let i = 0; i < 19; i++) for (let j = 0; j < 19; j++) { if (i > 5 && i < 13 && j > 5 && j < 13) continue; pins.push({ p: [CX - .95 + i * .1055, .46, -.95 + j * .1055], s: [.034, .4, .034] }) }
    const header: Item[] = []; for (let i = 0; i < 9; i++) for (let j = 0; j < 2; j++) header.push({ p: [-.1 + i * .2, .3, -3.0 + j * .2], s: [.05, .42, .05] })
    const posts: Item[] = []; for (const x of [-1, 1]) for (const z of [-1, 1]) posts.push({ p: [CX + x * 1.13, .3, z * 1.13], s: [.12, .16, .12] })
    return { ram, ics, icLegs, caps, res, ends, pins, header, posts }
  }, [])
  const route = useMemo(() => new THREE.CatmullRomCurve3([[RAMX + .62, .13, -1.95], [-1.95, .13, -1.95], [-1.1, .13, -.82], [CX - 1.12, .13, -.82]].map(p => new THREE.Vector3(...(p as [number, number, number]))), false, 'catmullrom', .02), [])
  const glow = (on: boolean) => ({ emissive: on ? COL.amber : '#000', emissiveIntensity: on ? .22 : 0 })
  return <>
    <RoundedBox args={[BW, .15, BD]} radius={.05} smoothness={3} receiveShadow><meshStandardMaterial color="#202226" metalness={.55} roughness={.42} /></RoundedBox>
    <mesh position={[0, .0765, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow><planeGeometry args={[BW - .06, BD - .06]} /><meshStandardMaterial map={t.art} metalnessMap={t.metal} metalness={1} roughness={.42} envMapIntensity={.9} /></mesh>
    {[[-4.62, -2.92], [4.62, -2.92], [-4.62, 2.92], [4.62, 2.92]].map(([x, z], i) => <group key={i} position={[x, .085, z]}><mesh rotation={[-Math.PI / 2, 0, 0]}><ringGeometry args={[.11, .21, 40]} /><meshStandardMaterial color={COL.titanium} metalness={1} roughness={.35} /></mesh><mesh rotation={[-Math.PI / 2, 0, 0]}><circleGeometry args={[.11, 32]} /><meshBasicMaterial color="#050607" /></mesh></group>)}
    <Many items={parts.caps} geo={m.box} mat={m.cap} /><Many items={parts.res} geo={m.box} mat={m.res} /><Many items={parts.ends} geo={m.box} mat={m.tin} shadow={false} />
    <Many items={parts.icLegs} geo={m.box} mat={m.tin} /><Many items={parts.ram} geo={m.box} mat={m.gold} />
    {parts.ics.map((i, k) => <RoundedBox key={k} args={[i.w, .15, i.d]} radius={.018} position={[i.x, .165, i.z]} castShadow><primitive object={m.epoxy} attach="material" /></RoundedBox>)}
    <Many items={[{ p: [-2.95, .3, 2.62], s: [.34, .42, .34] }, { p: [-2.5, .3, 2.62], s: [.34, .42, .34] }]} geo={m.can} mat={m.tin} />
    <mesh position={[.7, .13, -2.9]} castShadow><boxGeometry args={[1.95, .11, .44]} /><primitive object={m.epoxy} attach="material" /></mesh>
    <Many items={parts.header} geo={m.box} mat={m.gold} />

    {/* RAM: the mailbox and the counter variable both live here */}
    {RAMZ.map((z, i) => <RoundedBox key={i} args={[1.15, .19, .6]} radius={.02} position={[RAMX, .185, z]} castShadow onClick={pick(i ? 'ram' : 'counter')} {...over}>
      <meshStandardMaterial color="#1d1f23" roughness={.42} metalness={.25} {...glow(selected === 'ram' || (selected === 'counter' && !i))} /></RoundedBox>)}

    {/* processor, drawn exploded: socket, pins, carrier, die, lid */}
    <group onClick={pick('cpu')} {...over}>
      <RoundedBox args={[2.62, .16, 2.62]} radius={.05} position={[CX, .165, 0]} castShadow receiveShadow><meshStandardMaterial color="#141518" metalness={.5} roughness={.4} {...glow(selected === 'cpu')} /></RoundedBox>
      <Many items={parts.pins} geo={m.cyl} mat={m.gold} /><Many items={parts.posts} geo={m.can} mat={m.tin} />
      <group ref={glass} position={[CX, .82, 0]}><RoundedBox args={[2.2, .08, 2.2]} radius={.03}><meshPhysicalMaterial color="#e4eef5" transparent opacity={.24} roughness={.08} metalness={0} clearcoat={1} /></RoundedBox></group>
      <group ref={die} position={[CX, 1.28, 0]}><mesh castShadow><boxGeometry args={[1.8, .06, 1.8]} /><meshStandardMaterial color="#6b4528" metalness={.8} roughness={.4} /></mesh><mesh position={[0, .032, 0]} rotation={[-Math.PI / 2, 0, 0]}><planeGeometry args={[1.78, 1.78]} /><meshStandardMaterial map={t.die} metalness={.75} roughness={.3} /></mesh></group>
      <group ref={lid} position={[CX, 1.98, 0]}>
        <RoundedBox args={[2.36, .17, 2.36]} radius={.05} smoothness={4} castShadow><meshStandardMaterial color="#aab0b8" metalness={1} roughness={.28} /></RoundedBox>
        <mesh position={[0, .0862, 0]} rotation={[-Math.PI / 2, 0, 0]}><planeGeometry args={[2.26, 2.26]} /><meshStandardMaterial map={t.lid} metalness={.88} roughness={.38} /></mesh>
        {[-1, 1].flatMap(x => [-1, 1].map(z => <mesh key={`${x}${z}`} position={[x * 1.0, .088, z * 1.0]} rotation={[-Math.PI / 2, 0, 0]}><circleGeometry args={[.065, 24]} /><meshBasicMaterial color="#0b0c0e" /></mesh>))}
      </group>
    </group>

    <mesh><tubeGeometry args={[route, 80, .032, 10, false]} /><meshStandardMaterial ref={sig} color={COL.amber} emissive="#ff9424" emissiveIntensity={1.8} toneMapped={false} /></mesh>
    <group onClick={pick('link')} {...over}>
      <RoundedBox args={[.8, .34, .56]} radius={.04} position={[4.45, .26, 2.2]} castShadow><meshStandardMaterial color="#8f959d" metalness={1} roughness={.35} {...glow(selected === 'link')} /></RoundedBox>
      <mesh position={[5.35, .26, 2.2]} rotation={[0, 0, Math.PI / 2]} castShadow><cylinderGeometry args={[.085, .085, 1.1, 18]} /><meshStandardMaterial color="#111214" roughness={.7} /></mesh>
    </group>
    <Leader from={[RAMX, .3, -1.95]} to={[-3.7, 1.7, -2.5]}>RAM: mailbox + counter</Leader>
    <Leader from={[4.45, .45, 2.2]} to={[4.0, 1.45, 2.2]} side="left">GDB link to laptop</Leader>
    <mesh position={[0, -.13, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow><planeGeometry args={[60, 60]} /><shadowMaterial opacity={.5} /></mesh>
  </>
}

export default function Board3D({ selected, onSelect, running, resetKey, open }:
  { selected: Part | null; onSelect: (p: Part | null) => void; running: boolean; resetKey: number; open: boolean }) {
  return <Studio camera={[-4.4, 7.9, 11.6]} target={[.35, .4, .1]} resetKey={resetKey} animate={running} min={7} max={22} redraw={`${selected}${open}`} onMiss={() => onSelect(null)}
    label="Conceptual 3D board: RAM on the left, an exploded Cortex-M3 in the middle, and the GDB link to the laptop">
    <Scene selected={selected} onSelect={onSelect} running={running} open={open} />
  </Studio>
}
