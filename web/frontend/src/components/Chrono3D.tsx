// ChronoCore drawn as two timing rings. The arcs, colours and IRQ lamp follow the state of the
// browser copy of the specification model; this is not a picture of a physical chip.
import { Html, RoundedBox } from '@react-three/drei'
import { useMemo } from 'react'
import * as THREE from 'three'
import { COL, Item, Many, Studio } from './three'
export interface Chan { state: string; progress: number }

function Ring({ r, y, ch, name }: { r: number; y: number; ch: Chan; name: string }) {
  const p = Math.max(0, Math.min(1, ch.progress)), done = ch.state === 'DONE', armed = ch.state === 'ARMED'
  const col = done ? COL.amber : COL.cyan
  return <group position={[0, y, 0]}>
    <mesh rotation={[-Math.PI / 2, 0, 0]} castShadow><torusGeometry args={[r, .085, 20, 128]} /><meshStandardMaterial color={COL.copper} metalness={.95} roughness={.3} /></mesh>
    {(armed || done) && p > 0 && <mesh key={p.toFixed(4)} rotation={[-Math.PI / 2, 0, Math.PI / 2]} position={[0, .09, 0]} scale={[1, -1, 1]}><torusGeometry args={[r, .06, 14, 128, Math.max(.02, p * Math.PI * 2)]} /><meshStandardMaterial color={col} emissive={col} emissiveIntensity={1.1} toneMapped={false} side={THREE.DoubleSide} /></mesh>}
    <Html position={[r * .5, .1, r * .87]} style={{ pointerEvents: 'none', transform: 'translate(-50%,2px)' }}><span className="callout" style={{ borderColor: done ? COL.amber : armed ? COL.cyan : COL.titanium }}>{name} · {ch.state}{armed ? ` ${Math.round(p * 100)}%` : ''}</span></Html>
  </group>
}
export default function Chrono3D({ ch, irq, resetKey }: { ch: Chan[]; irq: boolean; resetKey: number }) {
  const g = useMemo(() => ({ box: new THREE.BoxGeometry(1, 1, 1), gold: new THREE.MeshStandardMaterial({ color: COL.gold, metalness: 1, roughness: .25 }), tin: new THREE.MeshStandardMaterial({ color: '#c9ced5', metalness: 1, roughness: .35 }) }), [])
  const marks = useMemo<Item[]>(() => Array.from({ length: 60 }, (_, i) => { const a = i / 60 * Math.PI * 2, L = i % 5 ? .1 : .22; return { p: [Math.cos(a) * 2.78, .02, Math.sin(a) * 2.78], r: -a, s: [L, .03, .025] } }), [])
  const pins = useMemo<Item[]>(() => { const o: Item[] = []; for (let i = 0; i < 18; i++) for (const s of [-1, 1]) o.push({ p: [-2.8 + i * .33, -.22, s * 3.3], s: [.14, .05, .34] }, { p: [s * 3.3, -.22, -2.8 + i * .33], s: [.34, .05, .14] }); return o }, [])
  return <Studio camera={[-3.6, 7.2, 8.8]} target={[0, .1, 0]} animate={false} redraw={JSON.stringify(ch) + irq} resetKey={resetKey} min={7} max={18} aspect={1.5} label={`ChronoCore model: channel 0 ${ch[0].state}, channel 1 ${ch[1].state}, IRQ ${irq ? 'asserted' : 'low'}`}>
    <RoundedBox args={[6.4, .36, 6.4]} radius={.1} position={[0, -.22, 0]} receiveShadow castShadow><meshStandardMaterial color="#191b1f" metalness={.5} roughness={.42} /></RoundedBox>
    <Many items={pins} geo={g.box} mat={g.gold} /><Many items={marks} geo={g.box} mat={g.tin} shadow={false} />
    <Ring r={2.3} y={.22} ch={ch[0]} name="Channel 0" /><Ring r={1.45} y={.62} ch={ch[1]} name="Channel 1" />
    <mesh position={[0, .35, 0]} castShadow><cylinderGeometry args={[.62, .7, .72, 48]} /><meshStandardMaterial color="#aab0b8" metalness={1} roughness={.28} /></mesh>
    <mesh position={[0, .715, 0]} rotation={[-Math.PI / 2, 0, 0]}><circleGeometry args={[.48, 48]} /><meshStandardMaterial color="#0d0f12" roughness={.3} /></mesh>
    <mesh position={[2.55, .12, -2.55]}><sphereGeometry args={[.2, 28, 20]} /><meshStandardMaterial color={irq ? COL.amber : '#3a3d43'} emissive={irq ? '#ff9424' : '#000'} emissiveIntensity={irq ? 2.6 : 0} toneMapped={!irq} /></mesh>
    <Html position={[2.55, .45, -2.55]} style={{ pointerEvents: 'none', transform: 'translate(-20%,-100%)' }}><span className="callout" style={{ borderColor: irq ? COL.amber : COL.titanium }}>IRQ 31 · {irq ? 'asserted' : 'low'}</span></Html>
    <mesh position={[0, -.42, 0]} rotation={[-Math.PI / 2, 0, 0]} receiveShadow><planeGeometry args={[60, 60]} /><shadowMaterial opacity={.5} /></mesh>
  </Studio>
}
