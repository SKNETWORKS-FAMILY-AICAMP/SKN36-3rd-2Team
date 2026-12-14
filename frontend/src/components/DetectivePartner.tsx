import { useEffect, useId, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Bot, Copy, ExternalLink, X } from 'lucide-react'
import {
  getDetectiveContext,
  type DetectiveContext,
} from '../api/httpApi'
import styles from './DetectivePartner.module.css'
import RemoteDetectiveConnection from './RemoteDetectiveConnection'
import DetectiveOllamaChat from './DetectiveOllamaChat'
import type { DetectiveNavigationTarget } from './DetectiveOllamaChat'
import { currentObjective, objectiveDescription, objectiveStatusLabel, objectiveTitle, type ObjectiveItem } from '../api/objectiveApi'

interface Props {
  sessionId: string
  inline?: boolean
  autoOpen?: boolean
  onClose?: () => void
  onNavigate?: (target: DetectiveNavigationTarget) => void
  objectives?: ObjectiveItem[]
  chapter?: string | null
  chapterLabel?: string
}

function ObjectiveSummary({ objectives = [], chapter, chapterLabel }: Pick<Props, 'objectives' | 'chapter' | 'chapterLabel'>) {
  const active = objectives.filter((item) => objectiveStatusLabel(item.status) === '진행 중')
  const current = currentObjective(objectives, chapter)
  const additional = active.filter((item) => item.objectiveId !== current?.objectiveId)
  const completed = objectives.filter((item) => objectiveStatusLabel(item.status) === '완료')

  return (
    <section
      className={styles.objectiveSummary}
      aria-label="현재 수사 상황"
    >
      <header className={styles.objectiveSummaryHead}>
        <div>
          <small>현재 수사 상황</small>
          <h3>{chapterLabel || chapter || '수사 진행 중'}</h3>
        </div>
        <span>{active.length ? `진행 중 ${active.length}개` : '필수 목표 확인'}</span>
      </header>

      {active.length === 0 ? (
        <p className={styles.objectiveEmpty}>
          현재 공개된 필수 목표를 모두 확인했습니다. 다음 조사 안내를 확인하세요.
        </p>
      ) : (
        <ul className={styles.objectiveList}>
          {current ? (
            <li key={current.objectiveId} aria-current="true">
              <strong>현재 목표 · {objectiveTitle(current)}</strong>
              <p>{objectiveDescription(current)}</p>
            </li>
          ) : null}
          {additional.slice(0, current ? 2 : 3).map((item) => (
            <li key={item.objectiveId}>
              <strong>{objectiveTitle(item)}</strong>
              <p>{objectiveDescription(item)}</p>
            </li>
          ))}
        </ul>
      )}

      {additional.length > (current ? 2 : 3) ? (
        <details>
          <summary>
            진행 중인 목표 {additional.length - (current ? 2 : 3)}개 더 보기
          </summary>
          <ul className={styles.objectiveList}>
            {additional.slice(current ? 2 : 3).map((item) => (
              <li key={item.objectiveId}>
                <strong>{objectiveTitle(item)}</strong>
                <p>{objectiveDescription(item)}</p>
              </li>
            ))}
          </ul>
        </details>
      ) : null}

      {completed.length > 0 ? (
        <details className={styles.completedObjectives}>
          <summary>완료한 목표 {completed.length}개</summary>
          <ul className={styles.objectiveList}>
            {completed.map((item) => (
              <li key={item.objectiveId}>
                <strong>{objectiveTitle(item)}</strong>
                <p>{objectiveDescription(item)}</p>
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </section>
  )
  mode?: 'chat' | 'external'
}

export default function DetectivePartner({
  sessionId,
  inline = false,
  autoOpen = false,
  onClose,
  mode = 'chat',
}: Props) {
  const titleId = useId()
  const externalMode = mode === 'external'
  const title = externalMode ? '외부 AI 연결' : '동료 형사'
  const dialog = useRef<HTMLDialogElement>(null)
  const preview = useRef<HTMLTextAreaElement>(null)
  const generation = useRef(0)

  const [dialogOpen, setDialogOpen] = useState(false)
  const [data, setData] = useState<DetectiveContext | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [status, setStatus] = useState('')

  useEffect(() => {
    if (!autoOpen || inline) return

    const element = dialog.current

    if (element && !element.open) {
      element.showModal()
      setDialogOpen(true)
    }
  }, [autoOpen, inline])

  const reset = () => {
    setDialogOpen(false)
    generation.current += 1
    setData(null)
    setBusy(false)
    setError('')
    setStatus('')
  }

  const load = async () => {
    if (busy) return

    const current = ++generation.current

    setBusy(true)
    setError('')
    setStatus('')
    setData(null)

    try {
      const result = await getDetectiveContext(sessionId)

      if (current === generation.current) {
        setData(result)
      }
    } catch (e) {
      if (current === generation.current) {
        setError(
          e instanceof Error
            ? e.message
            : '수사 기록을 불러오지 못했습니다.',
        )
      }
    } finally {
      if (current === generation.current) {
        setBusy(false)
      }
    }
  }

  const copy = async () => {
    if (!data) return

    try {
      await navigator.clipboard.writeText(data.prompt)
      setStatus('복사했습니다. ChatGPT에 붙여넣어 주세요.')
    } catch {
      preview.current?.focus()
      preview.current?.select()
      setStatus('자동 복사에 실패했습니다. 직접 복사해 주세요.')
    }
  }

  const content = (
    <>
        <header className={styles.header}>
          <Bot size={30} />

          <div className={styles.heading}>
            <h2 id={titleId}>{title}</h2>
            <small>{externalMode ? 'EXTERNAL AI TOOLS' : 'AI INVESTIGATION PARTNER'}</small>
          </div>

          <button
            type="button"
            className="btn btn--sm"
            aria-label="닫기"
            onClick={() => {
              if (inline) {
                reset()
                onClose?.()
              } else {
                dialog.current?.close()
              }
            }}
          >
            <X size={18} />
          </button>
        </header>

        {!externalMode && (inline || dialogOpen) && (
          <DetectiveOllamaChat
            key={sessionId}
            sessionId={sessionId}
          />
        )}

        {externalMode && (inline || dialogOpen) && (
          <div className={styles.externalContent}>
        <p className={styles.description}>
          확보한 증거를 바탕으로 자신의 ChatGPT와
          함께 사건을 추리해 보세요.
        </p>

        <div className={styles.notice}>
          외부 AI에 공유할 내용을 먼저 확인해 주세요.
          보호 증거는 제외되지만 직접 입력한 면담 질문이
          포함될 수 있습니다. 기록은 자동으로 전송되지 않습니다.
        </div>

        <button
          type="button"
          className="btn"
          onClick={() => void load()}
          disabled={busy}
        >
          {busy
            ? '수사 기록 조회 중...'
            : data
              ? '최신 수사 기록 불러오기'
              : '수사 기록 생성'}
        </button>

        {data && (
          <>
            <div className={styles.metrics}>
              <div>
                <small>확보한 증거</small>
                <strong>{data.evidenceCount}개</strong>
              </div>

              <div>
                <small>면담 기록이 있는 인물</small>
                <strong>{data.testimonyCount}명</strong>
              </div>
            </div>

            {data.transcriptsExcluded && (
              <p className={styles.notice}>
                보호 콘텐츠 정책에 따라 면담 기록은 제외됩니다.
              </p>
            )}

            <label htmlFor="detective-preview">
              공유할 수사 기록
            </label>

            <textarea
              id="detective-preview"
              ref={preview}
              className={styles.preview}
              value={data.prompt}
              readOnly
              rows={8}
              spellCheck={false}
            />

            <button
              type="button"
              className="btn btn--primary"
              onClick={() => void copy()}
            >
              <Copy size={16} />
              추리 프롬프트 복사
            </button>

            <a
              className={styles.external}
              href="https://chatgpt.com/"
              target="_blank"
              rel="noopener noreferrer"
              referrerPolicy="no-referrer"
            >
              <ExternalLink size={16} />
              ChatGPT 열기
            </a>
          </>
        )}

        {error && (
          <p className={styles.error} role="alert">
            {error}
          </p>
        )}

        {status && (
          <p className={styles.status} role="status">
            {status}
          </p>
        )}

        {(inline || dialogOpen) && (
          <RemoteDetectiveConnection sessionId={sessionId} />
        )}

        <small className={styles.footer}>
          외부 AI 연결은 선택 기능입니다.
        </small>
          </div>
        )}
    </>
  )

  if (inline) {
    return (
      <aside
        className={`${styles.inlinePanel} ${styles.chatDialog}`}
        aria-label="동료 형사"
      >
        {content}
      </aside>
    )
  }

  return (
    <>
      {!autoOpen && (
      <button
        type="button"
        className="btn btn--sm"
        aria-label={`${title} 열기`}
        aria-haspopup="dialog"
        onClick={() => {
          if (!dialog.current?.open) {
            dialog.current?.showModal()
            setDialogOpen(true)
          }
        }}
      >
        <Bot size={16} />
        <span className={styles.buttonLabel}>{title}</span>
      </button>
      )}

      {createPortal(
        <dialog
          ref={dialog}
          className={`${styles.dialog} ${externalMode ? '' : styles.chatDialog}`}
          aria-labelledby={titleId}
          onClose={() => {
            reset()
            onClose?.()
          }}
        >
          {content}
        </dialog>,
        document.body,
      )}
    </>
  )
}
