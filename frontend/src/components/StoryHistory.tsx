import { useEffect, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import {
  acknowledgeStoryEvent,
  getPendingStoryEvents,
  getStoryHistory,
  type PendingStoryEvent,
} from '../api/storyEventApi'
import { storyEventImageUrl } from '../api/httpApi'
import { useGameStore } from '../store/gameStore'
import styles from './StoryEventOverlay.module.css'
import StorySceneImage from './StorySceneImage'

interface Props {
  sessionId: string
  revision?: number
  /** 여는 버튼 안 내용(수사 도구 칸처럼 좁은 곳에서 아이콘·짧은 이름). 없으면 「사건 기록 보관함」 */
  label?: ReactNode
  /** 엔딩 이후에는 기록만 열람하고 pending 이벤트를 확인 처리하지 않는다. */
  readOnly?: boolean
  inline?: boolean
}

// STEP 64: 보관함 항목. unread = 서버가 준 미확인(pending) 기록
type ArchiveItem = PendingStoryEvent & { unread?: boolean }

interface HistorySnapshot {
  sessionId: string
  revision?: number
  items: ArchiveItem[]
}

/** 목록 미리보기 이미지(작게, 화면에 보일 때만 불러온다). 실패하면 숨긴다 */
function Thumb({ src }: { src: string }) {
  const [failed, setFailed] = useState(false)
  if (failed) return null
  return <img className={styles.archiveThumb} src={src} alt="" loading="lazy" draggable={false} onError={() => setFailed(true)} />
}

const historyImageSrc = (sessionId: string, eventKey: string) => {
  const original = storyEventImageUrl(sessionId, eventKey)
  const src = original.replace('/story-events/', '/story-events/history/')
  return src === original ? null : src
}

function HistoryImage({
  sessionId,
  eventKey,
}: {
  sessionId: string
  eventKey: string
}) {
  const src = historyImageSrc(sessionId, eventKey)
  if (!src) return null
  return <StorySceneImage key={src} src={src} />
}

export default function StoryHistory({
  sessionId,
  revision,
  label,
  readOnly = false,
  inline = false,
}: Props) {
  const inlineMode = inline && readOnly
  const dialogRef = useRef<HTMLDialogElement>(null)

  const [open, setOpen] = useState(false)
  const [snapshot, setSnapshot] =
    useState<HistorySnapshot | null>(null)

  const [selectedKey, setSelectedKey] =
    useState<string | null>(null)

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [retry, setRetry] = useState(0)
  // 보관함에서 미확인 기록을 읽고 바로 확인 처리
  const [acking, setAcking] = useState(false)
  const [ackError, setAckError] = useState<string | null>(null)
  const ackSelected = async (eventKey: string) => {
    if (acking) return
    setAcking(true)
    setAckError(null)
    try {
      await acknowledgeStoryEvent(sessionId, eventKey)
      await useGameStore.getState().refresh().catch(() => undefined)
      setRetry((value) => value + 1)
    } catch {
      setAckError('확인 처리에 실패했습니다. 다시 시도해 주세요.')
    } finally {
      setAcking(false)
    }
  }

  const items =
    snapshot?.sessionId === sessionId &&
    snapshot.revision === revision
      ? snapshot.items
      : []

  const selected = items.find(
    (item) => item.eventKey === selectedKey,
  )

  const chapters = Array.from(
    new Set(items.map((item) => item.chapter)),
  ).sort()

  useEffect(() => {
    if (!open || inlineMode) return

    const dialog = dialogRef.current
    if (!dialog) return

    if (!dialog.open) dialog.showModal()

    return () => {
      if (dialog.open) dialog.close()
    }
  }, [open, inlineMode])

  useEffect(() => {
    if (!open && !inlineMode) return

    let cancelled = false

    setLoading(true)
    setSnapshot(null)
    setError(null)

    // 열람 완료(history)와 미확인(pending)을 함께 보여 준다. 미확인 조회가 실패해도 열람 기록은 보인다
    Promise.all([
      getStoryHistory(sessionId),
      getPendingStoryEvents(sessionId).catch(() => [] as PendingStoryEvent[]),
    ])
      .then(([read, pending]) => {
        if (cancelled) return

        const readKeys = new Set(read.map((item) => item.eventKey))
        setSnapshot({
          sessionId,
          revision,
          items: [
            ...read,
            ...pending.filter((item) => !readKeys.has(item.eventKey)).map((item) => ({ ...item, unread: true })),
          ],
        })
      })
      .catch(() => {
        if (cancelled) return

        setError('사건 기록을 불러오지 못했습니다.')
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [open, inlineMode, sessionId, revision, retry])

  const close = () => {
    setOpen(false)
    setSelectedKey(null)
    setSnapshot(null)
    setError(null)
  }

  const historyBody = (
    <>
          {loading ? (
            <p role="status">사건 기록을 불러오는 중입니다.</p>
          ) : error ? (
            <div role="alert">
              <p>{error}</p>
              <button
                type="button"
                className={styles.secondary}
                onClick={() => setRetry((value) => value + 1)}
              >
                다시 시도
              </button>
            </div>
          ) : selected ? (
            <>
              <button
                type="button"
                className={styles.secondary}
                onClick={() => setSelectedKey(null)}
              >
                기록 목록으로
              </button>

              <p className={styles.kicker}>
                {selected.chapter} · {selected.unread ? '미확인' : '열람 완료'}
              </p>

              <h3 className={styles.title}>
                {selected.title}
              </h3>

              {selected.unread && (
                <p className={styles.hint}>
                  아직 확인 처리되지 않은 기록입니다. 다 읽은 뒤 아래 「확인 처리」를 누르면 열람 완료가 됩니다.
                </p>
              )}

              {selected.hasImage === true && selected.unread && (
                <StorySceneImage
                  key={`${sessionId}:${selected.eventKey}:pending`}
                  src={storyEventImageUrl(sessionId, selected.eventKey)}
                />
              )}

              {selected.hasImage === true && !selected.unread && (
                <HistoryImage
                  key={`${sessionId}:${selected.eventKey}`}
                  sessionId={sessionId}
                  eventKey={selected.eventKey}
                />
              )}

              <div className={styles.archiveText}>
                {selected.text}
              </div>

              {selected.unread && !readOnly && (
                <p className={styles.hint}>
                  <button type="button" className={styles.secondary} disabled={acking} onClick={() => void ackSelected(selected.eventKey)}>
                    {acking ? '확인 중…' : '읽었어요 · 확인 처리'}
                  </button>
                  {ackError && <span role="alert"> {ackError}</span>}
                </p>
              )}
              {selected.unread && readOnly && (
                <p className={styles.hint}>종료된 수사 기록은 읽기 전용으로 열람합니다.</p>
              )}
            </>
          ) : items.length === 0 ? (
            <p>아직 확인한 사건 기록이 없습니다.</p>
          ) : (
            <div className={styles.archiveList}>
              <p className={styles.hint}>
                열람 완료 기록 {items.filter((item) => !item.unread).length}개
                {items.some((item) => item.unread) && ` · 미확인 ${items.filter((item) => item.unread).length}개`}
              </p>

              {chapters.map((chapter) => (
                <section key={chapter}>
                  <h3 className={styles.archiveChapter}>
                    {chapter} · 열람 {items.filter((item) => item.chapter === chapter && !item.unread).length} / {items.filter((item) => item.chapter === chapter).length}
                  </h3>

                  {items
                    .filter((item) => item.chapter === chapter)
                    .map((item) => (
                      <button
                        type="button"
                        key={item.eventKey}
                        className={`${styles.archiveItem} ${item.unread ? styles.archiveUnread : ''}`}
                        onClick={() => setSelectedKey(item.eventKey)}
                      >
                        {item.hasImage === true && (() => {
                          const src = item.unread ? storyEventImageUrl(sessionId, item.eventKey) : historyImageSrc(sessionId, item.eventKey)
                          return src ? <Thumb src={src} /> : null
                        })()}
                        <span className={styles.archiveItemTitle}>{item.title}</span>
                        <small>{item.unread ? '미확인' : '열람 완료'}</small>
                      </button>
                    ))}
                </section>
              ))}
            </div>
          )}

    </>
  )

  if (inlineMode) {
    return (
      <section className={styles.archiveInline}
        aria-label="사건 기록 목록">
        {historyBody}
      </section>
    )
  }

  return (
    <>
      <button
        type="button"
        className="btn"
        onClick={() => {
          setSnapshot(null)
          setSelectedKey(null)
          setLoading(true)
          setOpen(true)
        }}
        aria-label={label ? '사건 기록 보관함' : undefined}
      >
        {label ?? '사건 기록 보관함'}
      </button>

      {/* 창은 body에 붙인다(수사 도구 칸 등 부모의 버튼 스타일이 창 안에 번지지 않게) */}
      {open && createPortal(
        <dialog
          ref={dialogRef}
          className={styles.archiveDialog}
          aria-labelledby="story-archive-title"
          onCancel={(event) => {
            event.preventDefault()
            close()
          }}
        >
          <header className={styles.archiveHeader}>
            <div>
              <span className={styles.caseNo}>
                CASE 001 / ARCHIVE
              </span>

              <h2 id="story-archive-title">
                사건 기록 보관함
              </h2>
            </div>

            <button
              type="button"
              className={styles.secondary}
              onClick={close}
            >
              닫기
            </button>
          </header>

          {historyBody}
        </dialog>,
        document.body,
      )}
    </>
  )
}
