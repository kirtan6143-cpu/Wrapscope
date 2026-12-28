// Shared helpers for the three 3D views. All lighting is generated locally (no downloads).
import { Canvas, useThree } from '@react-three/fiber'
import { Environment, Html, Lightformer, Line, OrbitControls } from '@react-three/drei'
import React, { ReactNode, useEffect, useLayoutEffect, useRef } from 'react'
import * as THREE from 'three'

export const COL = { copper: '#c47d48', amber: '#ffaa42', gold: '#e0b060', titanium: '#a9afb7', graphite: '#1b1d21', mint: '#65e0a3', coral: '#ff625c', cyan: '#76d9f4' }
export function rng(seed: number) { let s = seed; return () => (s = (s * 16807) % 2147483647) / 2147483647 }
export function canvasTex(draw: (g: CanvasRenderingContext2D, w: number, h: number) => void, w = 512, h = 512, srgb = true) {
  const c = document.createElement('canvas'); c.width = w; c.height = h
  draw(c.getContext('2d')!, w, h)
  const t = new THREE.CanvasTexture(c); t.anisotropy = 16; if (srgb) t.colorSpace = THREE.SRGBColorSpace
  return t
}
export type Item = { p: [number, number, number]; r?: number; s?: [number, number, number]; c?: string }
export function Many({ items, geo, mat, shadow = true }: { items: Item[]; geo: THREE.BufferGeometry; mat: THREE.Material; shadow?: boolean }) {
  const ref = useRef<THREE.InstancedMesh>(null!)
  useLayoutEffect(() => {
    const m = new THREE.Matrix4(), q = new THREE.Quaternion(), up = new THREE.Vector3(0, 1, 0), col = new THREE.Color()
    items.forEach((it, i) => {
      q.setFromAxisAngle(up, it.r ?? 0)
      m.compose(new THREE.Vector3(...it.p), q, new THREE.Vector3(...(it.s ?? [1, 1, 1])))
      ref.current.setMatrixAt(i, m); if (it.c) ref.current.setColorAt(i, col.set(it.c))
    })
    ref.current.instanceMatrix.needsUpdate = true; if (ref.current.instanceColor) ref.current.instanceColor.needsUpdate = true
    ref.current.computeBoundingSphere()
  }, [items])
  return <instancedMesh ref={ref} args={[geo, mat, items.length]} castShadow={shadow} receiveShadow />
}
// A label on a thin leader line, so it never has to sit on top of the part it names.
export function Leader({ from, to, children, side = 'right', color = '#f5f2ea' }: { from: [number, number, number]; to: [number, number, number]; children: ReactNode; side?: 'left' | 'right'; color?: string }) {
  return <>
    <Line points={[from, to]} color={color} lineWidth={1.4} />
    <mesh position={from}><sphereGeometry args={[0.045, 12, 12]} /><meshBasicMaterial color={color} /></mesh>
    <Html position={to} zIndexRange={[10, 0]} style={{ transform: side === 'left' ? 'translate(-100%,-100%)' : 'translate(0,-100%)', pointerEvents: 'none' }}><div className="callout" style={{ borderColor: color }}>{children}</div></Html>
  </>
}
function Redraw({ on }: { on: unknown }) { const inv = useThree(s => s.invalidate); useEffect(() => { inv() }, [on, inv]); return null }

// On narrow screens the camera steps back so the whole model stays in view.
function Fit({ camera, ctl, aspect }: { camera: [number, number, number]; ctl: React.MutableRefObject<any>; aspect: number }) {
  const { size, camera: cam, invalidate } = useThree()
  const k = Math.max(1, aspect / (size.width / size.height))
  useEffect(() => { cam.position.set(camera[0] * k, camera[1] * k, camera[2] * k); ctl.current?.update(); ctl.current?.saveState(); invalidate() }, [k])
  return null
}
export function Studio({ children, camera, target = [0, 0, 0], resetKey = 0, animate, min = 6, max = 20, redraw, onMiss, label, aspect = 1.4 }:
  { children: ReactNode; camera: [number, number, number]; target?: [number, number, number]; resetKey?: number; animate: boolean; min?: number; max?: number; redraw?: unknown; onMiss?: () => void; label: string; aspect?: number }) {
  const ctl = useRef<any>(null)
  useEffect(() => { ctl.current?.reset() }, [resetKey])
  return <Canvas shadows dpr={[1, 1.75]} frameloop={animate ? 'always' : 'demand'} camera={{ position: camera, fov: 30 }} gl={{ antialias: true }} onPointerMissed={onMiss} aria-label={label} role="img"
    onCreated={({ gl }) => { gl.toneMapping = THREE.ACESFilmicToneMapping; gl.toneMappingExposure = 1.0 }}>
    <Redraw on={redraw} />
    {/* softboxes: a large overhead key, a cool rim and a small warm kicker */}
    <Environment resolution={256} frames={1}>
      <color attach="background" args={['#07080a']} />
      <Lightformer form="rect" intensity={2.6} color="#ffffff" position={[0, 7, -3]} scale={[12, 5, 1]} rotation={[Math.PI / 2, 0, 0]} />
      <Lightformer form="rect" intensity={3.2} color="#f2f6ff" position={[-8, 3, 1]} scale={[3, 8, 1]} rotation={[0, Math.PI / 2, 0]} />
      <Lightformer form="rect" intensity={1.4} color="#ffd6a8" position={[8, 2, 3]} scale={[2, 6, 1]} rotation={[0, -Math.PI / 2, 0]} />
      <Lightformer form="rect" intensity={1.0} color="#dfe7f2" position={[0, 2, 9]} scale={[10, 2, 1]} rotation={[0, Math.PI, 0]} />
    </Environment>
    <ambientLight intensity={0.12} />
    <directionalLight position={[-3, 9, 4]} intensity={1.7} color="#ffffff" castShadow shadow-mapSize={[2048, 2048]} shadow-bias={-0.0004} shadow-camera-left={-7} shadow-camera-right={7} shadow-camera-top={6} shadow-camera-bottom={-6} />
    {children}
    <OrbitControls ref={ctl} makeDefault enablePan={false} enableDamping={false} minDistance={min} maxDistance={max * 2} minPolarAngle={0.15} maxPolarAngle={1.35} target={target} />
    <Fit camera={camera} ctl={ctl} aspect={aspect} />
  </Canvas>
}
