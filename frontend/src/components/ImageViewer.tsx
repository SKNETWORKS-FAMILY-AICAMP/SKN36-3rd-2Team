import { useEffect, useRef, useState, type PointerEvent } from 'react'
import { createPortal } from 'react-dom'
import { Maximize2, Minimize2, RotateCw, RefreshCcw, X, ZoomIn, ZoomOut } from 'lucide-react'
import styles from './ImageViewer.module.css'

const MIN_SCALE = 1
const MAX_SCALE = 6
const STEP = 1.25

type View = { scale: number; x: number; y: number; rot: number }
const clampScale = (v: number) => Math.min(MAX_SCALE, Math.max(MIN_SCALE, v))
// 원래 크기로 돌아오면 이동값도 비운다
const zoomed = (v: View, factor: number): View => {
  const scale = clampScale(v.scale * factor)
  return scale === MIN_SCALE ? { ...v, scale, x: 0, y: 0 } : { ...v, scale }
}

/** 증거 사진 확대 뷰어: 휠·버튼 확대, 드래그 이동, 두 손가락 확대, 회전, 초기화, 전체 화면 */
export default function ImageViewer({ src, onClose }: { src: string; onClose: () => void }) {
  const [view, setView] = useState<View>({ scale: 1, x: 0, y: 0, rot: 0 })
  const [failed, setFailed] = useState(false)
  const [full, setFull] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const stage = useRef<HTMLDivElement>(null)
  const pointers = useRef(new Map<number, { x: number; y: number }>())
  const pinchDist = useRef(0)

  // 휠은 passive가 아니어야 뒤 화면이 같이 스크롤되지 않는다
  useEffect(() => {
    const el = stage.current
    if (!el) return
    const onWheel = (e: WheelEvent) => {
      e.preventDefault()
      setView((v) => zoomed(v, e.deltaY < 0 ? STEP : 1 / STEP))
    }
    el.addEventListener('wheel', onWheel, { passive: false })
    return () => el.removeEventListener('wheel', onWheel)
  }, [])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape' && !document.fullscreenElement) onClose() }
    const onFull = () => setFull(!!document.fullscreenElement)
    window.addEventListener('keydown', onKey)
    document.addEventListener('fullscreenchange', onFull)
    return () => {
      window.removeEventListener('keydown', onKey)
      document.removeEventListener('fullscreenchange', onFull)
      if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined)
    }
  }, [onClose])

  const toggleFull = () => {
    if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined)
    else void root.current?.requestFullscreen?.().catch(() => undefined)
  }

  const distance = () => {
    const [a, b] = [...pointers.current.values()]
    return Math.hypot(a.x - b.x, a.y - b.y)
  }
  const onDown = (e: PointerEvent) => {
    e.currentTarget.setPointerCapture(e.pointerId)
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY })
    if (pointers.current.size === 2) pinchDist.current = distance()
  }
  const onMove = (e: PointerEvent) => {
    const prev = pointers.current.get(e.pointerId)
    if (!prev) return
    pointers.current.set(e.pointerId, { x: e.clientX, y: e.clientY })
    if (pointers.current.size === 2) {
      const d = distance()
      if (pinchDist.current) setView((v) => zoomed(v, d / pinchDist.current))
      pinchDist.current = d
    } else if (pointers.current.size === 1) {
      const dx = e.clientX - prev.x
      const dy = e.clientY - prev.y
      setView((v) => (v.scale > MIN_SCALE ? { ...v, x: v.x + dx, y: v.y + dy } : v))
    }
  }
  const onUp = (e: PointerEvent) => {
    pointers.current.delete(e.pointerId)
    pinchDist.current = 0
  }

  const reset = () => setView({ scale: 1, x: 0, y: 0, rot: 0 })

  return createPortal(
    <div ref={root} className={styles.overlay} role="dialog" aria-modal="true" aria-label="증거 사진 확대">
      <div className={styles.bar}>
        <button type="button" onClick={() => setView((v) => zoomed(v, 1 / STEP))} aria-label="축소"><ZoomOut size={18} /></button>
        <span className={styles.ratio} aria-live="polite">{Math.round(view.scale * 100)}%</span>
        <button type="button" onClick={() => setView((v) => zoomed(v, STEP))} aria-label="확대"><ZoomIn size={18} /></button>
        <button type="button" onClick={() => setView((v) => ({ ...v, rot: (v.rot + 90) % 360 }))} aria-label="회전"><RotateCw size={18} /></button>
        <button type="button" onClick={reset} aria-label="처음 상태로"><RefreshCcw size={18} /></button>
        <button type="button" onClick={toggleFull} aria-label={full ? '전체 화면 끄기' : '전체 화면'}>
          {full ? <Minimize2 size={18} /> : <Maximize2 size={18} />}
        </button>
        <button type="button" className={styles.close} onClick={onClose} aria-label="닫기"><X size={18} /></button>
      </div>
      <div
        ref={stage}
        className={`${styles.stage} ${view.scale > MIN_SCALE ? styles.movable : ''}`}
        onPointerDown={onDown}
        onPointerMove={onMove}
        onPointerUp={onUp}
        onPointerCancel={onUp}
        onDoubleClick={() => setView((v) => (v.scale > MIN_SCALE ? { ...v, scale: 1, x: 0, y: 0 } : zoomed(v, 2)))}
      >
        {failed ? (
          <p className={styles.error}>사진을 불러올 수 없습니다. 닫고 증거 기록을 확인해 주세요.</p>
        ) : (
          <img
            src={src}
            alt=""
            draggable={false}
            style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale}) rotate(${view.rot}deg)` }}
            onError={() => setFailed(true)}
          />
        )}
      </div>
    </div>,
    document.body,
  )
}