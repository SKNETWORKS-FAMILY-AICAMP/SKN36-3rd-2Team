import { useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { useGameStore } from '../store/gameStore'
import { useGameSettings } from '../store/gameSettings'
import { activateAudio, playCue, stopAudio, syncAudio } from '../lib/gameAudio'
import { createProgressObserver } from '../lib/progressEffects'
import styles from './GameEffects.module.css'

export default function GameEffects() {
  const { pathname } = useLocation()
  const sessionId = useGameStore((s) => s.session?.sessionId)
  const [notice, setNotice] = useState<{ sessionId: string; chapter: string; serial: number } | null>(null)
  useEffect(() => {
    let serial = 0
    let timer: number | undefined
    const observe = createProgressObserver(useGameStore.getState().session)
    const gesture = (e: Event) => { if (e.isTrusted) activateAudio() }
    window.addEventListener('pointerdown', gesture, true)
    window.addEventListener('keydown', gesture, true)
    document.addEventListener('visibilitychange', syncAudio)
    const offSettings = useGameSettings.subscribe(syncAudio)
    const offGame = useGameStore.subscribe((state, prev) => {
      if (state.session === prev.session) return
      const event = observe(state.session)
      if (state.session?.sessionId !== prev.session?.sessionId) {
        window.clearTimeout(timer)
        setNotice(null)
      }
      if (!state.session || state.session.phase !== 'INVESTIGATION') return
      if (event.chapter) {
        window.clearTimeout(timer)
        setNotice({ sessionId: state.session.sessionId, chapter: event.chapter, serial: ++serial })
        timer = window.setTimeout(() => setNotice(null), 1800)
      }
      if (event.evidence) void playCue('evidence')
      else if (event.chapter) void playCue('chapter')
    })
    return () => {
      window.clearTimeout(timer)
      window.removeEventListener('pointerdown', gesture, true)
      window.removeEventListener('keydown', gesture, true)
      document.removeEventListener('visibilitychange', syncAudio)
      offSettings()
      offGame()
      stopAudio()
    }
  }, [])

  if (!notice || notice.sessionId !== sessionId || pathname === '/' || pathname === '/final') return null
  return <div key={notice.serial} className={styles.chapterNotice} role="status">
    <span>CASE 001 · 사건 기록</span>
    <strong>{notice.chapter} · 조사 단계 전환</strong>
  </div>
}
