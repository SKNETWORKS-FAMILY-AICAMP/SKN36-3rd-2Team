import { useEffect, useState } from 'react'
import { TEXT_SPEED_DELAY, useGameSettings } from '../store/gameSettings'

const reduceMotion = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

/**
 * 인물 답변 타이핑 효과. 보통 속도는 기존 약 2.5초 이내 출력을 유지한다.
 * 누르면 바로 전체를 보여 준다. 동작 줄이기 설정이면 효과 없이 전체를 보여 준다.
 */
export default function TypingText({ text, onTick, onDone }: { text: string; onTick?: () => void; onDone?: () => void }) {
  const speed = useGameSettings((s) => s.textSpeed)
  const [n, setN] = useState(() => (reduceMotion() || speed === 'instant' ? text.length : 0))
  const done = n >= text.length

  useEffect(() => {
    if (done) onDone?.()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [done, text])

  useEffect(() => {
    if (done) return
    if (speed === 'instant' || reduceMotion()) {
      setN(text.length)
      return
    }
    const step = Math.max(1, Math.ceil(text.length / 80))
    // normal은 기존 면담의 30ms 간격을 그대로 유지한다.
    const delay = speed === 'normal' ? 30 : TEXT_SPEED_DELAY[speed]
    const t = setTimeout(() => { setN((v) => Math.min(text.length, v + step)); onTick?.() }, delay)
    return () => clearTimeout(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [n, done, text, speed])

  return (
    <span onClick={() => setN(text.length)} title={done ? undefined : '눌러서 바로 보기'} style={done ? undefined : { cursor: 'pointer' }}>
      {text.slice(0, n)}
      {/* 타이핑 중에만 보이는 넘기기 안내. 누르면 바로 전체(위 onClick) */}
      {!done && (
        <em aria-hidden="true" style={{ marginLeft: 8, fontStyle: 'normal', fontSize: 11, opacity: 0.6, whiteSpace: 'nowrap' }}>
          ▶ 누르면 전체 보기
        </em>
      )}
    </span>
  )
}
