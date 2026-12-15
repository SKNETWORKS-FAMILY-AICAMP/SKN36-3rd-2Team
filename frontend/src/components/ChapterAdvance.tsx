import { forwardRef, useEffect, useImperativeHandle, useRef, useState } from 'react'
import { api } from '../api/client'
import { ApiHttpError } from '../api/httpApi'
import { getPendingStoryEvents, isInterludeEvent } from '../api/storyEventApi'
import { isExpandedSession } from '../api/types'
import { useGameStore } from '../store/gameStore'
import TypingText from './TypingText'
import { withParticle } from '../lib/korean'
import styles from './ChapterAdvance.module.css'

const BRANCH = ['CH02', 'CH03']
const DESC: Record<string, string> = {
  CH00: '프롤로그',
  CH01: '초기 수사',
  CH02: '2016년 기록 조사',
  CH03: '2026년 사건 밤 조사',
  CH04: '최종 추리',
}
// 챕터 도입 글. 프롤로그에서 공개된 수준만 쓴다(진상·인물·증거 ID 금지)
const INTRO: Record<string, string[]> = {
  CH01: ['2026년 10월 17일 밤, 세린국제학교 구 본관.', '동창회가 열린 건물에서 한 사람이 숨진 채 발견됐다. 조사는 이 밤부터 다음 날까지 이어진다. 현장과 사람들의 말을 먼저 확인한다.'],
  CH02: ['다음 날 아침. 관계자들은 아직 학교에 남아 있다.', '10년 전, 같은 학교에서 한 학생의 이름이 기록에서 사라졌다. 오래된 문서와 그때의 사람들을 다시 찾아본다.'],
  CH03: ['다시 사건이 있던 밤으로 돌아간다.', '누가 어디에 있었는지, 서로의 말을 기록과 맞춰 본다.'],
  CH04: ['흩어져 있던 기록이 한곳으로 모이고 있다.', '이제 남은 것은 그날 밤을 하나의 이야기로 세우는 일이다.'],
}
// 챕터 도입 이미지. 챕터 이름 수준의 공개 장소만 쓴다(증거·인물 암시 금지).
// 전용 이미지가 오면 assets/chapter/chNN.webp로 바꾼다. 지금은 기존 배경(임시)
const INTRO_IMAGE: Record<string, string> = {
  CH01: 'assets/backgrounds/bg_lobby_optimized.webp',
  CH02: 'assets/backgrounds/bg_albumroom.webp',
  CH03: 'assets/backgrounds/bg_corridor.webp',
  CH04: 'assets/backgrounds/bg_meeting.webp',
}
const introKey = (sessionId: string, code: string) => `serin-chapter-intro-v1:${sessionId}:${code}`
function introSeen(sessionId: string, code: string) {
  try { return localStorage.getItem(introKey(sessionId, code)) === 'done' } catch { return false }
}
function markIntroSeen(sessionId: string, code: string) {
  try { localStorage.setItem(introKey(sessionId, code), 'done') } catch { /* 저장소 사용 불가 */ }
}

/** 서버 next_chapter_choices와 같은 규칙으로 버튼 후보만 만든다. 이동 가능 여부는 서버가 최종 판단한다 */
function chapterOptions(current = '', unlocked: string[]): { code: string; revisit?: boolean }[] {
  const locked = (c: string) => !unlocked.includes(c)
  if (current === 'CH00') return [{ code: 'CH01' }]
  if (current === 'CH01') return BRANCH.filter(locked).map((code) => ({ code }))
  if (!locked('CH04')) {
    if (current === 'CH04' && !locked('CH02')) return [{ code: 'CH02', revisit: true }]
    if (current === 'CH02') return [{ code: 'CH04', revisit: true }]
    return []
  }
  if (!BRANCH.includes(current)) return []
  const rest = BRANCH.filter(locked)
  if (rest.length) return rest.map((code) => ({ code }))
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
export interface ChapterAdvanceHandle {
  goToScholarship: () => void
}

const ChapterAdvance = forwardRef<ChapterAdvanceHandle>(function ChapterAdvance(_props, ref) {
  const session = useGameStore((s) => s.session)
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<string | null>(null)
  const [titles, setTitles] = useState<Record<string, string>>({})
  // 서버 전환이 성공한 챕터의 도입 화면(없으면 null)
  const [intro, setIntro] = useState<string | null>(null)
  // 못 불러온 도입 이미지(실패해도 글과 버튼은 그대로)
  const [introImgFailed, setIntroImgFailed] = useState<string | null>(null)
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
  }, [sessionId, session?.revision])
  useEffect(() => {
    if (!intro) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') setIntro(null) }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [intro])

  // 챕터가 새로 열리는 순간 알림(처음 불러올 때는 띄우지 않고, 이후 새로 생긴 것만)
  const newlyOpenKey = (session?.advanceableChapters ?? []).filter((c) => !(session?.unlockedChapters ?? []).includes(c)).join(',')
  const seenOpenRef = useRef<{ sid: string; keys: string[] } | null>(null)
  const [opened, setOpened] = useState<string[]>([])
  useEffect(() => {
    if (!sessionId) return
    const keys = newlyOpenKey ? newlyOpenKey.split(',') : []
    const prev = seenOpenRef.current
    seenOpenRef.current = { sid: sessionId, keys }
    if (!prev || prev.sid !== sessionId) return
    const fresh = keys.filter((k) => !prev.keys.includes(k))
    if (fresh.length) setOpened(fresh)
  }, [sessionId, newlyOpenKey])
  useEffect(() => {
    if (!opened.length) return
    const t = window.setTimeout(() => setOpened([]), 6000)
    return () => window.clearTimeout(t)
  }, [opened])
  const openedNote = opened.length ? (
    <div className={styles.toast} role="status">
      <strong>새 챕터 열림</strong>
      <span>{withParticle(opened.map((c) => (titles[c] && titles[c] !== c ? `${c} · ${titles[c]}` : DESC[c] ? `${c} · ${DESC[c]}` : c)).join(', '), '으로(로)')} 이동할 수 있어요. 「다음 챕터」를 눌러 보세요.</span>
    </div>
  ) : null

  const introView = intro && sessionId ? (
    <div className={styles.introBackdrop} role="dialog" aria-modal="true" aria-labelledby="chapter-intro-title">
      <div className={styles.intro}>
        {INTRO_IMAGE[intro] && introImgFailed !== intro && (
          <img className={styles.introImage} src={`${import.meta.env.BASE_URL}${INTRO_IMAGE[intro]}`} alt="" draggable={false} onError={() => setIntroImgFailed(intro)} />
        )}
        <p className={styles.introCode}>{intro}</p>
        <h2 id="chapter-intro-title" className="serif">{titles[intro] && titles[intro] !== intro ? titles[intro] : DESC[intro] ?? intro}</h2>
        {(INTRO[intro] ?? []).map((line) => <p key={line} className={styles.introLine}><TypingText text={line} /></p>)}
        <button type="button" className="btn btn--primary" autoFocus onClick={() => setIntro(null)}>조사 시작</button>
      </div>
    </div>
  ) : null

  const unlocked = session?.unlockedChapters ?? []
  // 서버가 알려 준 「지금 이동할 수 있는 챕터」. 없으면(구버전 서버) 기존처럼 후보만 보여 준다
  const advanceable = session?.advanceableChapters
  const baseOptions = chapterOptions(session?.currentChapter, unlocked)
  const options = advanceable
    ? [
        ...baseOptions,
        ...advanceable.filter((c) => c !== session?.currentChapter && !baseOptions.some((o) => o.code === c)).map((code) => ({ code, revisit: unlocked.includes(code) })),
      ]
    : baseOptions
  const newlyOpen = advanceable ? advanceable.filter((c) => !unlocked.includes(c)) : []
  const go = async (target: string) => {
    if (!session || busy || session.revision === undefined) return
    setBusy(true)
    setMessage(null)
    const { refresh, handleEvents } = useGameStore.getState()
    try {
      const events = await api.advanceChapter(session.sessionId, session.revision, target)
      await refresh()
      await handleEvents(events)
      setOpen(false)
      // 서버 전환 성공 뒤에만, 이 판에서 처음 들어온 챕터면 도입 화면
      if (INTRO[target] && !introSeen(session.sessionId, target)) {
        markIntroSeen(session.sessionId, target)
        // 서버가 이 챕터의 전환 시네마틱을 대기열에 넣었으면 짧은 도입은 띄우지 않는다(기능이 꺼져 있거나 조회 실패면 기존 도입)
        const hasInterlude = await getPendingStoryEvents(session.sessionId)
          .then((items) => items.some((item) => item.chapter === target && isInterludeEvent(item)), () => false)
        if (!hasInterlude && useGameStore.getState().session?.sessionId === session.sessionId) setIntro(target)
      }
    } catch (error: unknown) {
      const stale = error instanceof ApiHttpError && error.message.includes('게임 상태가 변경')
      if (stale) await refresh().catch(() => undefined)
      setMessage(stale ? '진행 상태가 갱신되었습니다. 다시 선택해 주세요.' : errorText(error))
    } finally {
      setBusy(false)
    }
  }

  // The recovery CTA reuses the existing chapter transition, refresh, event,
  // intro and error-handling code. No parallel mutation route is introduced.
  useImperativeHandle(ref, () => ({
    goToScholarship() {
      if (busy || session?.currentChapter !== 'CH03' || session.phase !== 'INVESTIGATION' ||
          !isExpandedSession(session) || !advanceable?.includes('CH02')) return
      setOpen(true)
      void go('CH02')
    },
  }))

  if (!session || session.phase !== 'INVESTIGATION' || !isExpandedSession(session) || !options.length) return <>{introView}{openedNote}</>
  return (
    <div ref={wrapRef} className={styles.wrap}>
      <button type="button" aria-expanded={open} className={newlyOpen.length ? styles.ready : undefined} onClick={() => { setMessage(null); setOpen((o) => !o) }}>
        {busy ? '챕터 이동 중…' : '다음 챕터'}
        {!busy && newlyOpen.length > 0 && <span className={styles.badge}>새 챕터 열림</span>}
      </button>
      {open && (
        <div className={styles.menu} role="dialog" aria-label="챕터 이동" aria-busy={busy}>
          {options.map(({ code, revisit }) => {
            const blocked = advanceable ? !advanceable.includes(code) : false
            return (
              <button key={code} type="button" disabled={busy || blocked} onClick={() => void go(code)}>
                <strong>{titles[code] && titles[code] !== code ? titles[code] : DESC[code] ?? code}</strong>
                {DESC[code] && !blocked && <small>{DESC[code]}{code === 'CH02' && !revisit ? ' · 먼저 진행 권장' : ''}</small>}
                {blocked ? <span className={styles.blocked}>
                  <small>아직 잠겨 있습니다</small>
                  <span className={styles.blockerList}>
                    {(session.chapterBlockers?.[code] ?? [
                      '현재 목표와 힌트를 확인하세요.',
                    ]).map((reason) => <span key={reason}>{reason}</span>)}
                  </span>
                </span> : newlyOpen.includes(code) ? <small className={styles.open}>새로 열림</small> : revisit && <small>다시 조사</small>}
              </button>
            )
          })}
          {!advanceable && <p className={styles.note}>조건을 채우면 이동할 수 있어요. 아직이면 이동할 때 안내가 나와요.</p>}
          {busy && <p role="status">서버에서 다음 조사 단계를 확인하고 있습니다.</p>}
          {message && <p role="status">{message}</p>}
        </div>
      )}
      {introView}
      {openedNote}
    </div>
  )
})

export default ChapterAdvance
