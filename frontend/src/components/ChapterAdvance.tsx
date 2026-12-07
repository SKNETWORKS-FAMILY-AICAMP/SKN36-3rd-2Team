import { useEffect, useRef, useState } from 'react'
import { api } from '../api/client'
import { ApiHttpError } from '../api/httpApi'
import { isExpandedSession } from '../api/types'
import { useGameStore } from '../store/gameStore'
import styles from './ChapterAdvance.module.css'

const BRANCH = ['CH02', 'CH03']
const DESC: Record<string, string> = {
  CH02: '2016년 기록 조사',
  CH03: '2026년 사건 밤 조사',
  CH04: '최종 추리',
}

/** 서버 next_chapter_choices와 같은 규칙으로 버튼 후보만 만든다. 이동 가능 여부는 서버가 최종 판단한다 */
function chapterOptions(current = '', unlocked: string[]): { code: string; revisit?: boolean }[] {
  const locked = (c: string) => !unlocked.includes(c)
  if (current === 'CH00') return [{ code: 'CH01' }]
  if (current === 'CH01') return BRANCH.filter(locked).map((code) => ({ code }))
  if (!BRANCH.includes(current)) return []
  const rest = BRANCH.filter(locked)
  if (rest.length) return rest.map((code) => ({ code }))
  if (!locked('CH04')) return []
  const other = BRANCH.find((c) => c !== current)!
  return [{ code: 'CH04' }, { code: other, revisit: true }]
}

function errorText(error: unknown): string {
  if (!(error instanceof ApiHttpError)) return error instanceof Error ? error.message : '챕터를 옮기지 못했습니다.'
  if (error.status === 503) return '챕터 진행 기능을 준비 중입니다. 잠시 후 다시 시도해 주세요.'
  const text = /[가-힣]/.test(error.message) ? error.message : '지금은 이 챕터로 이동할 수 없습니다.'
  return error.status === 409 ? `${text} 「목표」 또는 「힌트」를 확인해 보세요.` : text
}

/** 수사 화면 상단 「다음 챕터」 버튼. 선택지를 보여 주고 서버에 전환을 요청한다 */
export default function ChapterAdvance() {
  const session = useGameStore((s) => s.session)
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [titles, setTitles] = useState<Record<string, string>>({})
  const sessionId = session?.sessionId
  const wrapRef = useRef<HTMLDivElement>(null)

  // 열려 있을 때 바깥 클릭·Esc로 닫는다
  useEffect(() => {
    if (!open) return
    const onPointer = (e: PointerEvent) => { if (!wrapRef.current?.contains(e.target as Node)) setOpen(false) }
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('pointerdown', onPointer)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('pointerdown', onPointer)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])
  
  useEffect(() => {
    if (!sessionId) return
    api.getChapterTitles(sessionId).then(setTitles, () => setTitles({}))
  }, [sessionId])

  const options = chapterOptions(session?.currentChapter, session?.unlockedChapters ?? [])
  if (!session || session.phase !== 'INVESTIGATION' || !isExpandedSession(session) || !options.length) return null

  const go = async (target: string) => {
    if (busy || session.revision === undefined) return
    setBusy(true)
    setMessage(null)
    const { refresh, handleEvents } = useGameStore.getState()
    try {
      const events = await api.advanceChapter(session.sessionId, session.revision, target)
      await refresh()
      await handleEvents(events)
      setOpen(false)
    } catch (error: unknown) {
      const stale = error instanceof ApiHttpError && error.message.includes('게임 상태가 변경')
      if (stale) await refresh().catch(() => undefined)
      setMessage(stale ? '진행 상태가 갱신되었습니다. 다시 선택해 주세요.' : errorText(error))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div ref={wrapRef} className={styles.wrap}>
      <button type="button" aria-expanded={open} onClick={() => { setMessage(null); setOpen((o) => !o) }}>{busy ? '챕터 이동 중…' : '다음 챕터'}</button>
      {open && (
        <div className={styles.menu} role="dialog" aria-label="챕터 이동" aria-busy={busy}>
          {options.map(({ code, revisit }) => (
            <button key={code} type="button" disabled={busy} onClick={() => void go(code)}>
              {titles[code] && titles[code] !== code ? `${code} · ${titles[code]}` : code}
              {DESC[code] && <small>{DESC[code]}{code === 'CH02' && !revisit ? ' · 먼저 진행 권장' : ''}</small>}
              {revisit && <small>다시 조사</small>}
            </button>
          ))}
          {busy && <p role="status">서버에서 다음 조사 단계를 확인하고 있습니다.</p>}
          {message && <p role="status">{message}</p>}
        </div>
      )}
    </div>
  )
}
