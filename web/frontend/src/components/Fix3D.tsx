// Three instruction plates. Heights and colours come from the real halfwords (old XOR new).
import { useFrame } from '@react-three/fiber'
import { Html, RoundedBox } from '@react-three/drei'
import { useMemo, useRef } from 'react'
import * as THREE from 'three'
import { COL, Studio } from './three'
export interface Word { a: number; b: number; x: number; oldAsm: string; newAsm: string }

function Bit({ on, changed, picked, x, onPick }: { on: number; changed: boolean; picked: boolean; x: number; onPick: () => void }) {
  const ref = useRef<THREE.Mesh>(null!)
  const to = changed ? .24 : .13
  useFrame(({ invalidate }, dt) => { const y = ref.current.position.y; if (Math.abs(to - y) > .002) { ref.current.position.y = y + (to - y) * Math.min(1, dt * 8); invalidate() } })
  return <mesh ref={ref} position={[x, .13, 0]} castShadow onClick={e => { if (e.delta <= 4) { e.stopPropagation(); onPick() } }} onPointerOver={() => { document.body.style.cursor = 'pointer' }} onPointerOut={() => { document.body.style.cursor = '' }}>
    <boxGeometry args={[.3, .2, .46]} />
    <meshStandardMaterial color={changed ? COL.amber : on ? COL.copper : '#2a2d32'} metalness={changed ? .35 : .85} roughness={.32} emissive={changed ? '#ff9424' : '#000'} emissiveIntensity={changed ? (on ? .75 : .22) : 0} />
    <Html center position={[0, .16, 0]} style={{ pointerEvents: 'none' }} zIndexRange={[5, 0]}><span className="mono" style={{ fontSize: 13, fontWeight: 600, color: picked ? '#fff' : changed ? '#1a1106' : on ? '#1a1106' : '#8b919a', textDecoration: picked ? 'underline' : 'none' }}>{on}</span></Html>
  </mesh>
}
export default function Fix3D({ words, show, pick, onPick, resetKey }: { words: Word[]; show: 'old' | 'new'; pick: [number, number] | null; onPick: (p: [number, number]) => void; resetKey: number }) {
  const xs = useMemo(() => Array.from({ length: 16 }, (_, k) => -2.88 + k * .36 + Math.floor(k / 4) * .12), [])
  return <Studio camera={[-.7, 7.6, 6.1]} target={[0, .05, -.1]} animate={false} redraw={show + JSON.stringify(pick) + words.length} resetKey={resetKey} min={5} max={16} aspect={1.55} label="Three instruction plates with 16 bits each; changed bits are raised and amber">
    {words.map((w, i) => <group key={i} position={[0, .3 - i * .3, -1.75 + i * 1.8]}>
      <RoundedBox args={[6.7, .16, .98]} radius={.05} receiveShadow castShadow><meshStandardMaterial color="#1c1e22" metalness={.6} roughness={.38} /></RoundedBox>
      {xs.map((x, k) => { const bit = 15 - k; return <Bit key={k} x={x} on={((show === 'old' ? w.a : w.b) >> bit) & 1} changed={!!((w.x >> bit) & 1)} picked={!!pick && pick[0] === i && pick[1] === bit} onPick={() => onPick([i, bit])} /> })}
      <Html position={[-3.3, .1, -.62]} style={{ pointerEvents: 'none', transform: 'translate(0,-125%)' }}><span className="mono" style={{ whiteSpace: 'nowrap', fontSize: 14 }}><b style={{ color: show === 'old' ? COL.coral : COL.mint }}>{(show === 'old' ? w.a : w.b).toString(16).padStart(4, '0')}</b>  {show === 'old' ? w.oldAsm : w.newAsm}</span></Html>
    </group>)}
  </Studio>
}
