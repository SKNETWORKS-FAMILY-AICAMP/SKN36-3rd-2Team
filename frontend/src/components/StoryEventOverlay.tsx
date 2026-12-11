import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useLocation } from 'react-router-dom'
import {
  acknowledgeStoryEvent,
  getPendingStoryEvents,
  isInterludeEvent,
  type PendingStoryEvent,
} from '../api/storyEventApi'
import { storyEventImageUrl } from '../api/httpApi'
import { playCue } from '../lib/gameAudio'
import { useGameStore } from '../store/gameStore'
import { NPC_PUBLIC } from '../data/characters'
import CharacterPortrait from './CharacterPortrait'
import StoryHistory from './StoryHistory'
import StorySceneImage from './StorySceneImage'
import TypingText from './TypingText'
import { Archive, Bot } from 'lucide-react'
import styles from './StoryEventOverlay.module.css'

interface EventQueue {
  sessionId: string
  revision: number | undefined
  items: PendingStoryEvent[]
}

interface DeferredEvents {
  sessionId: string
  eventKeys: string[]
}

// 서버가 제공한 단일 본문을 읽기용 페이지로 나눕니다.
// 장면, 사건 시각 또는 대사를 새로 생성하지 않습니다.
function splitStoryText(text: string, limit = 650): string[] {
  const chars = Array.from(text)
  const pages: string[] = []
  let start = 0

  while (start < chars.length) {
    let end = Math.min(start + limit, chars.length)
    if (end < chars.length) {
      // 문단/공백 경계를 우선하고, 찾지 못하면 길이 기준으로 나눕니다.
      for (let i = end; i > start + Math.floor(limit / 2); i -= 1) {
        if (/\s/u.test(chars[i - 1])) {
          end = i
          break
        }
      }
    }
    pages.push(chars.slice(start, end).join(''))
    start = end
  }

  return pages.length ? pages : ['']
}

// 전환 장면 본문을 대사 한 줄씩으로 나눈다(빈 줄 제외). 내용은 바꾸지 않는다
function splitLines(text: string): string[] {
  const lines = text.split(/\r?\n/).map((line) => line.trim()).filter(Boolean)
  return lines.length ? lines : ['']
}

type Speaker =
  | { kind: 'partner' }
  | { kind: 'investigator' }
  | { kind: 'npc'; id: string; name: string }
  | { kind: 'narration' }

// 줄 맨 앞 「이름:」으로 화자를 고르고, 이름은 지운 대사만 돌려준다(모르는 이름이면 줄 그대로 내레이션)
function parseLine(line: string): { speaker: Speaker; message: string } {
  const m = /^([가-힣A-Za-z]{1,8}(?: [가-힣A-Za-z]{1,8})?)\s*[:：]\s*(.*)$/su.exec(line)
  if (!m) return { speaker: { kind: 'narration' }, message: line }
  const [, name, rest] = m
  if (name === '동료 형사') return { speaker: { kind: 'partner' }, message: rest }
  if (name === '탐정' || name === '수사관') return { speaker: { kind: 'investigator' }, message: rest }
  if (name === '내레이션' || name === '나레이션') return { speaker: { kind: 'narration' }, message: rest }
  const npc = NPC_PUBLIC.find((n) => n.name === name)
  if (npc) return { speaker: { kind: 'npc', id: npc.id, name: npc.name }, message: rest }
  return { speaker: { kind: 'narration' }, message: line }
}

function SpeakerBadge({ speaker }: { speaker: Speaker }) {
  if (speaker.kind === 'partner') {
    return <span className={`${styles.speaker} ${styles.partner}`} title="동료 형사"><Bot size={30} aria-hidden="true" /><span className={styles.srOnly}>동료 형사</span></span>
  }
  if (speaker.kind === 'investigator') {
    return <img className={styles.speaker} src={`${import.meta.env.BASE_URL}assets/characters/investigator.webp`} alt="탐정" title="탐정" draggable={false} />
  }
  if (speaker.kind === 'npc') {
    return <CharacterPortrait id={speaker.id as Parameters<typeof CharacterPortrait>[0]['id']} alt={speaker.name} standing={false} className={styles.speaker} />
  }
  return null
}

interface ReadingPosition {
  sessionId: string
  eventKey: string
  index: number
}

export default function StoryEventOverlay() {
  const { pathname } = useLocation()
  // 화면 상단 도구 줄의 자리(#story-archive-slot). 있으면 보관함 버튼을 거기에 넣어 입력창·지목 버튼과 겹치지 않게 한다
  const [slot, setSlot] = useState<HTMLElement | null>(null)
  // 화면 전환 애니메이션이 끝난 뒤에 자리가 생겨도 놓치지 않게 DOM 변화를 지켜본다
  useEffect(() => {
    const update = () => setSlot(document.getElementById('story-archive-slot'))
    update()
    const observer = new MutationObserver(update)
    observer.observe(document.body, { childList: true, subtree: true })
    return () => observer.disconnect()
  }, [])

  const sessionId = useGameStore((s) => s.session?.sessionId)
  const revision = useGameStore((s) => s.session?.revision)
  const phase = useGameStore((s) => s.session?.phase)

  const [queue, setQueue] = useState<EventQueue | null>(null)
  const [deferred, setDeferred] = useState<DeferredEvents>({
    sessionId: '',
    eventKeys: [],
  })

  const [reading, setReading] = useState<ReadingPosition | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [retry, setRetry] = useState(0)

  const busyRef = useRef(false)
  const dialogRef = useRef<HTMLDialogElement>(null)
  const textRef = useRef<HTMLDivElement>(null)

  // 조사 단계에서만 스토리 이벤트를 표시합니다.
  const enabled =
    Boolean(sessionId) &&
    phase === 'INVESTIGATION' &&
    pathname !== '/' &&
    pathname !== '/story' &&
    pathname !== '/final'

  // 세션 및 revision 변경 시 승인된 이벤트를 다시 조회합니다.
  useEffect(() => {
    if (!enabled || !sessionId) {
      setQueue(null)
      setError(null)
      return
    }

    let cancelled = false

    // 새 목록이 올 때까지 기존 목록을 유지해 장면 사이에 게임 화면이 비치지 않게 한다
    setError(null)

    getPendingStoryEvents(sessionId)
      .then((items) => {
        if (cancelled) return

        const latest = useGameStore.getState().session

        // 이전 세션 또는 revision의 응답은 폐기합니다.
        if (
          latest?.sessionId !== sessionId ||
          latest?.revision !== revision
        ) {
          return
        }

        setQueue({
          sessionId,
          revision,
          items,
        })
        setError(null)
      })
      .catch(() => {
        if (cancelled) return

        const latest = useGameStore.getState().session

        if (
          latest?.sessionId !== sessionId ||
          latest?.revision !== revision
        ) {
          return
        }

        setQueue(null)
        setError('사건 기록을 불러오지 못했습니다.')
      })

    return () => {
      cancelled = true
    }
  }, [enabled, sessionId, revision, pathname, retry])

  // 현재 세션의 이벤트만 표시합니다. revision이 바뀐 직후에는 새 목록이 올 때까지 직전 목록을 씁니다.
  const items =
    queue &&
    queue.sessionId === sessionId
      ? queue.items
      : []

  const deferredKeys =
    deferred.sessionId === sessionId
      ? deferred.eventKeys
      : []

  const current = enabled
    ? items.find((item) => !deferredKeys.includes(item.eventKey))
    : undefined

  // 미확인 목록만 재열람할 수 있으며 서버가 더 이상 반환하지 않는
  // 이벤트는 표시하지 않습니다. 본문을 브라우저 저장소에 저장하지 않습니다.
  const deferredCount = items.filter((item) => deferredKeys.includes(item.eventKey)).length
  // 전환 장면은 대사 한 줄이 한 페이지(프롤로그처럼), 증거 기록은 기존처럼 긴 본문 페이지
  const cinematic = current ? isInterludeEvent(current) : false
  const pages = current ? (cinematic ? splitLines(current.text) : splitStoryText(current.text)) : ['']
  const pageIndex = reading && reading.sessionId === sessionId && reading.eventKey === current?.eventKey
    ? Math.min(reading.index, pages.length - 1)
    : 0
  const lastPage = pageIndex === pages.length - 1
  // 챕터 전환 시네마틱: 서버 pending 순서 그대로, 같은 챕터의 남은 전환 장면 수만 센다
  const line = cinematic ? parseLine(pages[pageIndex]) : null
  const sceneLeft = current && cinematic
    ? items.filter((item) => isInterludeEvent(item) && item.chapter === current.chapter).length
    : 0
  // 전환 스토리가 새 챕터로 처음 뜰 때 한 번만 효과음
  const cuedRef = useRef('')
  useEffect(() => {
    if (!sessionId || !current || !cinematic) return
    const key = `${sessionId}:${current.chapter}`
    if (cuedRef.current === key) return
    cuedRef.current = key
    void playCue('chapter')
  }, [sessionId, current, cinematic])

  const movePage = (index: number) => {
    if (!sessionId || !current || busyRef.current) return
    setReading({
      sessionId,
      eventKey: current.eventKey,
      index: Math.max(0, Math.min(index, pages.length - 1)),
    })
  }

  useEffect(() => {
    if (textRef.current) textRef.current.scrollTop = 0
  }, [sessionId, current?.eventKey, pageIndex])

  // Native dialog takes priority over investigation popups.
  useEffect(() => {
    if (!current) return

    const dialog = dialogRef.current
    if (!dialog) return

    const previousFocus = document.activeElement
    const previousOverflow = document.body.style.overflow

    if (!dialog.open) {
      dialog.showModal()
    }

    document.body.style.overflow = 'hidden'

    dialog
      .querySelector<HTMLButtonElement>('[data-primary]')
      ?.focus()

    return () => {
      if (dialog.open) dialog.close()

      document.body.style.overflow = previousOverflow

      if (
        previousFocus instanceof HTMLElement &&
        previousFocus.isConnected
      ) {
        previousFocus.focus()
      }
    }
  }, [current?.eventKey, sessionId])

  // 나중에 보기는 서버 ACK를 생성하지 않습니다.
  const defer = () => {
    if (!sessionId || !current || busyRef.current) return

    setDeferred((previous) => {
      const previousKeys =
        previous.sessionId === sessionId
          ? previous.eventKeys
          : []

      return {
        sessionId,
        eventKeys: [
          ...new Set([
            ...previousKeys,
            current.eventKey,
          ]),
        ],
      }
    })

    setReading(null)
    setError(null)
  }

  const reopenDeferred = () => {
    if (!sessionId || busyRef.current || deferredCount === 0) return
    // 서버 응답에 아직 포함된 미확인 기록만 다시 순서대로 표시합니다.
    setReading(null)
    setDeferred({ sessionId, eventKeys: [] })
    setError(null)
  }

  // 현재 이벤트 확인 및 서버 상태 동기화
  const acknowledge = async () => {
    if (!sessionId || !current || !lastPage || busyRef.current) return

    const activeSession = sessionId
    const activeRevision = revision
    const eventKey = current.eventKey

    const latest = useGameStore.getState().session

    if (
      latest?.sessionId !== activeSession ||
      latest?.revision !== activeRevision
    ) {
      setQueue(null)
      setRetry((value) => value + 1)
      return
    }

    busyRef.current = true
    setBusy(true)
    setError(null)

    try {
      await acknowledgeStoryEvent(
        activeSession,
        eventKey,
      )

      // 다른 게임으로 이동했다면 이전 응답을 적용하지 않습니다.
      if (
        useGameStore.getState().session?.sessionId !==
        activeSession
      ) {
        return
      }

      // 확인한 장면만 목록에서 빼서 다음 장면이 바로 이어지게 한다. 서버 목록은 아래에서 다시 받는다
      setReading(null)
      setQueue((previous) =>
        previous && previous.sessionId === activeSession
          ? { ...previous, items: previous.items.filter((item) => item.eventKey !== eventKey) }
          : previous,
      )

      try {
        await useGameStore.getState().refresh()

        if (
          useGameStore.getState().session?.sessionId ===
          activeSession
        ) {
          setRetry((value) => value + 1)
        }
      } catch {
        if (
          useGameStore.getState().session?.sessionId ===
          activeSession
        ) {
          setError(
            '기록 확인은 저장됐지만 진행 상태 갱신에 실패했습니다.',
          )
        }
      }
    } catch {
      if (
        useGameStore.getState().session?.sessionId ===
        activeSession
      ) {
        setError(
          '기록 확인에 실패했습니다. 다시 시도해 주세요.',
        )
      }
    } finally {
      busyRef.current = false
      setBusy(false)
    }
  }

  // 조회 오류 또는 상태 갱신 실패 시 최신 상태부터 복구합니다.
  const retryPending = async () => {
    if (!sessionId || busyRef.current) return

    const activeSession = sessionId

    busyRef.current = true
    setBusy(true)
    setError(null)

    try {
      await useGameStore.getState().refresh()

      if (
        useGameStore.getState().session?.sessionId ===
        activeSession
      ) {
        setRetry((value) => value + 1)
      }
    } catch {
      if (
        useGameStore.getState().session?.sessionId ===
        activeSession
      ) {
        setError('진행 상태를 불러오지 못했습니다.')
      }
    } finally {
      busyRef.current = false
      setBusy(false)
    }
  }

  if (!enabled) return null

  if (!current) {


    // 오른쪽 「수사 도구」 칸 안이면 좁은 칸에 맞게 아이콘·짧은 이름으로
    const inRail = !!slot?.closest('nav')
    if (inRail && slot && document.body.contains(slot)) {
      return createPortal(
        <>
          {sessionId && (
            <StoryHistory
              key={sessionId}
              sessionId={sessionId}
              revision={revision}
              label={<><Archive size={19} aria-hidden="true" /><span>기록</span>{deferredCount > 0 && <small>미확인 {deferredCount}</small>}</>}
            />
          )}
          {error ? (
            <button type="button" disabled={busy} onClick={() => void retryPending()} title={error}>
              <span>{busy ? '확인 중' : '다시 확인'}</span>
            </button>
          ) : deferredCount > 0 ? (
            <button type="button" disabled={busy} onClick={reopenDeferred} title={`미확인 사건 기록 ${deferredCount}개`}>
              <span>미확인 보기</span><small>{deferredCount}개</small>
            </button>
          ) : null}
        </>,
        slot,
      )
    }

    const noticeBody = (
      <>
        {error ? (
          <>
            <span role="status">{error}</span>
            <button type="button" disabled={busy} onClick={() => void retryPending()}>
              {busy ? '확인 중…' : '다시 확인'}
            </button>
          </>
        ) : deferredCount > 0 ? (
          <>
            <span role="status">미확인 사건 기록 {deferredCount}개</span>
            <button type="button" disabled={busy} onClick={reopenDeferred}>
              기록 다시 보기
            </button>
          </>
        ) : null}

        {sessionId && (
          <StoryHistory
            key={sessionId}
            sessionId={sessionId}
            revision={revision}
          />
        )}
      </>
    )
    // 상단 자리가 있으면 거기에(겹침 없음), 없으면 기존처럼 오른쪽 아래에 띄운다
    return slot && document.body.contains(slot)
      ? createPortal(<div className={styles.noticeInline}>{noticeBody}</div>, slot)
      : <div className={styles.notice}>{noticeBody}</div>
  }

  return (
    <dialog
      ref={dialogRef}
      className={`${styles.dialog} ${cinematic ? styles.cinematic : ''}`}
      aria-labelledby="story-event-title"
      aria-describedby="story-event-text"
      onCancel={(event) => {
        event.preventDefault()
        event.stopPropagation()

        if (!busyRef.current) defer()
      }}
    >
        <div className={styles.header}>
          <span className={styles.caseNo}>
            CASE 001
          </span>

          <span className={styles.chapter}>
            {current.chapter}
          </span>
        </div>

        <p className={styles.kicker}>
          {cinematic ? '챕터 전환' : '사건 기록'}
          {cinematic
            ? sceneLeft > 1 && <span className={styles.pendingCount}>남은 장면 {sceneLeft}개</span>
            : items.length > 1 && <span className={styles.pendingCount}>미확인 {items.length}개</span>}
        </p>

        <h2
          id="story-event-title"
          className={styles.title}
        >
          {current.title}
        </h2>

        <div className={styles.rule} />

        {sessionId && current.hasImage === true && (
          <StorySceneImage
            key={`${sessionId}:${current.eventKey}`}
            src={storyEventImageUrl(sessionId, current.eventKey)}
          />
        )}

        {line ? (
          // 전환 장면: 화자 초상화(동료 형사는 AI 아이콘) + 대사, 내레이션은 아이콘 없이 기울임꼴
          <div
            id="story-event-text"
            ref={textRef}
            className={`${styles.lineBox} ${line.speaker.kind === 'narration' ? styles.narration : ''}`}
            tabIndex={0}
            key={`${sessionId}:${current.eventKey}:${pageIndex}`}
          >
            <SpeakerBadge speaker={line.speaker} />
            <p className={styles.lineText}><TypingText text={line.message} /></p>
          </div>
        ) : (
          // 증거 기록: 글이 밀리지 않게 타이핑 없이 바로 전체
          <div
            id="story-event-text"
            ref={textRef}
            className={styles.storyText}
            tabIndex={0}
            key={`${sessionId}:${current.eventKey}:${pageIndex}`}
          >
            {pages[pageIndex]}
          </div>
        )}

        {/* 전환 장면은 대사 번호 없이(화면을 짧게), 증거 기록만 본문 번호 */}
        {!cinematic && pages.length > 1 && (
          <p className={styles.pageNumber} aria-live="polite">
            본문 {pageIndex + 1} / {pages.length}
          </p>
        )}

        {error && (
          <p
            className={styles.error}
            role="alert"
          >
            {error}
          </p>
        )}

        <div className={styles.actions}>
          {pages.length > 1 && (
            <button
              type="button"
              className={styles.secondary}
              disabled={busy || pageIndex === 0}
              onClick={() => {
                movePage(pageIndex - 1)
                if (pageIndex === 1) dialogRef.current?.querySelector<HTMLButtonElement>('[data-primary]')?.focus()
              }}
            >
              {cinematic ? '이전 대사' : '이전 페이지'}
            </button>
          )}
          <button
            type="button"
            className={styles.secondary}
            onClick={defer}
            disabled={busy}
          >
            나중에 보기
          </button>

          <button
            type="button"
            data-primary
            className={styles.primary}
            onClick={() => lastPage ? void acknowledge() : movePage(pageIndex + 1)}
            disabled={busy}
          >
            {busy ? '기록 중…' : !lastPage ? (cinematic ? '다음 대사' : '다음 페이지') : cinematic && sceneLeft > 1 ? '다음 장면' : '확인하고 계속'}
          </button>
        </div>

        {!cinematic && (
        <p className={styles.hint}>
          나중에 보기를 선택하면 확인 처리되지 않습니다. 미확인 기록은 「기록」에서 다시 열 수 있습니다.
        </p>
        )}
    </dialog>
  )
}