import { useEffect, useRef, useState } from 'react'
import {
  getStoryHistory,
  type PendingStoryEvent,
} from '../api/storyEventApi'
import { storyEventImageUrl } from '../api/httpApi'
import styles from './StoryEventOverlay.module.css'

interface Props {
  sessionId: string
  revision?: number
}

interface HistorySnapshot {
  sessionId: string
  revision?: number
  items: PendingStoryEvent[]
}

function HistoryImage({
  sessionId,
  eventKey,
}: {
  sessionId: string
  eventKey: string
}) {
  const [failed, setFailed] = useState(false)

  const original = storyEventImageUrl(sessionId, eventKey)
  const src = original.replace(
    '/story-events/',
    '/story-events/history/',
  )

  if (failed || original === src) return null

  return (
    <img
      className={styles.storyImage}
      src={src}
      alt=""
      decoding="async"
      draggable={false}
      onError={() => setFailed(true)}
    />
  )
}

export default function StoryHistory({
  sessionId,
  revision,
}: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)

  const [open, setOpen] = useState(false)
  const [snapshot, setSnapshot] =
    useState<HistorySnapshot | null>(null)

  const [selectedKey, setSelectedKey] =
    useState<string | null>(null)

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [retry, setRetry] = useState(0)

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
    if (!open) return

    const dialog = dialogRef.current
    if (!dialog) return

    if (!dialog.open) dialog.showModal()

    return () => {
      if (dialog.open) dialog.close()
    }
  }, [open])

  useEffect(() => {
    if (!open) return

    let cancelled = false

    setLoading(true)
    setSnapshot(null)
    setError(null)

    getStoryHistory(sessionId)
      .then((result) => {
        if (cancelled) return

        setSnapshot({
          sessionId,
          revision,
          items: result,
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
  }, [open, sessionId, revision, retry])

  const close = () => {
    setOpen(false)
    setSelectedKey(null)
    setSnapshot(null)
    setError(null)
  }

  return (
    <>
      <button
        type="button"
        onClick={() => {
          setSnapshot(null)
          setSelectedKey(null)
          setLoading(true)
          setOpen(true)
        }}
      >
        사건 기록 보관함
      </button>

      {open && (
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
                {selected.chapter} · 열람 완료
              </p>

              <h3 className={styles.title}>
                {selected.title}
              </h3>

              {selected.hasImage === true && (
                <HistoryImage
                  key={`${sessionId}:${selected.eventKey}`}
                  sessionId={sessionId}
                  eventKey={selected.eventKey}
                />
              )}

              <div className={styles.archiveText}>
                {selected.text}
              </div>
            </>
          ) : items.length === 0 ? (
            <p>아직 확인한 사건 기록이 없습니다.</p>
          ) : (
            <div className={styles.archiveList}>
              <p className={styles.hint}>
                열람 완료 기록 {items.length}개
              </p>

              {chapters.map((chapter) => (
                <section key={chapter}>
                  <h3 className={styles.archiveChapter}>
                    {chapter}
                  </h3>

                  {items
                    .filter((item) => item.chapter === chapter)
                    .map((item) => (
                      <button
                        type="button"
                        key={item.eventKey}
                        className={styles.archiveItem}
                        onClick={() => setSelectedKey(item.eventKey)}
                      >
                        <span>{item.title}</span>
                        <small>열람 완료</small>
                      </button>
                    ))}
                </section>
              ))}
            </div>
          )}
        </dialog>
      )}
    </>
  )
}
