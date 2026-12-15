import { useEffect, useLayoutEffect, useId, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Target, X } from 'lucide-react'

import {
  getDetectiveGuidance,
  type DetectiveGuidance,
} from '../api/httpApi'

import type {
  DetectiveNavigationTarget,
} from './DetectiveOllamaChat'

import { useGameStore } from '../store/gameStore'
import styles from './InvestigationGoal.module.css'

interface Props {
  sessionId: string
  onNavigate?: (target: DetectiveNavigationTarget) => void
  scholarshipRecovery?: { description: string; onNavigate?: () => void }
}

export default function InvestigationGoal({
  sessionId,
  onNavigate,
  scholarshipRecovery,
}: Props) {
  const trigger = useRef<HTMLButtonElement>(null)
  const panel = useRef<HTMLElement>(null)

  const [position, setPosition] = useState({
    left: 12,
    top: 60,
    width: 360,
    maxHeight: 420,
  })
  const titleId = useId()
  const revision = useGameStore(s => s.session?.revision)

  const [open, setOpen] = useState(false)
  const [retry, setRetry] = useState(0)
  const [step, setStep] = useState(0)
  const [snapshot, setSnapshot] = useState<{
    key: string
    guidance: DetectiveGuidance
  } | null>(null)
  const [failure, setFailure] = useState<{
    key: string
    text: string
  } | null>(null)

  const key = `${sessionId}:${revision}:${retry}`

  useEffect(() => {
    if (!open || revision === undefined) return

    let active = true
    setStep(0)
    setSnapshot(null)
    setFailure(null)

    void getDetectiveGuidance(
      sessionId,
      '다음조사행동을추천해줘',
    ).then(guidance => {
      if (active) setSnapshot({ key, guidance })
    }).catch(() => {
      if (active) setFailure({
        key,
        text: '현재 수사 목표를 확인하지 못했습니다.',
      })
    })

    return () => { active = false }
  }, [open, sessionId, revision, key])

  const guidance =
    snapshot?.key === key ? snapshot.guidance : null

  const error = failure?.key === key ? failure.text : ''

  const paragraphs = (guidance?.answer ?? '')
    .split(/\r?\n\s*\r?\n/)
    .map(text => text.trim())
    .filter(Boolean)

  const lines = (guidance?.answer ?? '')
    .split(/\r?\n/)
    .map(text => text.trim())
    .filter(Boolean)

  const currentGoal = (
    lines.find(text => /^현재 목표\s*[:：]/.test(text))
    ?? lines[0]
    ?? '현재 공개된 목표를 확인하세요.'
  ).replace(/^현재 목표\s*[:：]\s*/, '').trim() || '현재 수사 목표를 확인하세요.'

  const direction = paragraphs[1] ?? lines[1]
    ?? '현재 확보한 자료와 공개된 조사 대상을 확인하세요.'

  const target: DetectiveNavigationTarget | null =
    guidance && (
      guidance.nextLocationId
      || guidance.nextCharacterId
      || guidance.nextToolId
    )
      ? {
          locationId: guidance.nextLocationId,
          characterId: guidance.nextCharacterId,
          actionLabel: guidance.nextActionLabel,
          toolId: guidance.nextToolId,
        }
      : guidance?.targetChapter === 'CH04' && guidance.chapterReady
        ? { toolId: 'reconstruction' }
        : null

  const close = () => {
    setOpen(false)
    trigger.current?.focus({ preventScroll: true })
  }

  useLayoutEffect(() => {
    if (!open) return

    const updatePosition = () => {
      const rect = trigger.current?.getBoundingClientRect()
      if (!rect) return

      const width = Math.min(360, window.innerWidth - 24)

      const left = Math.max(
        12,
        Math.min(
          rect.right - width,
          window.innerWidth - width - 12,
        ),
      )

      const top = Math.max(
        8,
        Math.min(rect.bottom + 8, window.innerHeight - 120),
      )

      setPosition({
        left,
        top,
        width,
        maxHeight: window.innerHeight - top - 12,
      })
    }

    updatePosition()
    panel.current?.focus({ preventScroll: true })

    window.addEventListener('resize', updatePosition)
    window.addEventListener('scroll', updatePosition, true)

    return () => {
      window.removeEventListener('resize', updatePosition)
      window.removeEventListener('scroll', updatePosition, true)
    }
  }, [open])

  useEffect(() => {
    if (!open) return

    const outside = (event: PointerEvent) => {
      if (!(event.target instanceof Node)) return

      if (
        !trigger.current?.contains(event.target)
        && !panel.current?.contains(event.target)
      ) {
        setOpen(false)
      }
    }

    const escape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        setOpen(false)
        trigger.current?.focus({ preventScroll: true })
      }
    }

    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)

    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [open])

  return (
    <>
      <button
        type="button"
        className="btn btn--sm"
        aria-label="현재 수사 목표 열기"
        ref={trigger}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? `${titleId}-panel` : undefined}
        onClick={() => {
          if (open) {
            close()
            return
          }

          setSnapshot(null)
          setFailure(null)
          setStep(0)
          setOpen(true)
        }}
      >
        <Target size={16} />
        <span className={styles.buttonLabel}>목표</span>
      </button>

      {open && createPortal(
      <section
        ref={panel}
        id={`${titleId}-panel`}
        className={styles.popover}
        style={position}
        role="dialog"
        aria-modal="false"
        aria-labelledby={titleId}
        tabIndex={-1}
      >
        <header className={styles.header}>
          <Target size={23} />
          <h2 id={titleId}>현재 수사 목표</h2>
          <button
            type="button"
            className="btn btn--sm"
            aria-label="목표 닫기"
            onClick={close}
          >
            <X size={17} />
          </button>
        </header>

        {open && (
          <div className={styles.body} aria-live="polite">
            {scholarshipRecovery && (
              <article className={styles.goalCard}>
                <small>2016년 기록 추가 조사</small>
                <p>{scholarshipRecovery.description}</p>
                {scholarshipRecovery.onNavigate && (
                  <button type="button" className="btn btn--primary" onClick={() => {
                    close()
                    scholarshipRecovery.onNavigate?.()
                  }}>CH02로 이동</button>
                )}
              </article>
            )}
            {error ? (
              <>
                <p role="alert">{error}</p>
                <button
                  type="button"
                  className="btn"
                  onClick={() => setRetry(value => value + 1)}
                >
                  다시 확인
                </button>
              </>
            ) : !guidance ? (
              <p role="status">현재 수사 목표를 확인하는 중입니다.</p>
            ) : (
              <>
                <article className={styles.goalCard}>
                  <small>
                    {step === 0 ? '현재 목표'
                      : step === 1 ? '다음 조사 방향'
                      : '구체적 조사 행동'}
                  </small>

                  <p>
                    {step === 0 ? currentGoal
                      : step === 1 ? direction
                      : guidance.answer}
                  </p>
                </article>

                <div className={styles.actions}>
                  {step > 0 && (
                    <button
                      type="button"
                      className="btn btn--sm"
                      onClick={() => setStep(value => value - 1)}
                    >
                      이전 안내
                    </button>
                  )}

                  {step < 2 && (
                    <button
                      type="button"
                      className="btn btn--primary"
                      onClick={() => setStep(value => value + 1)}
                    >
                      {step === 0 ? '다음 행동 확인' : '구체적 힌트 보기'}
                    </button>
                  )}

                  {step === 2 && target && onNavigate && (
                    <button
                      type="button"
                      className="btn btn--primary"
                      onClick={() => {
                        close()
                        onNavigate(target)
                      }}
                    >
                      {guidance.nextActionLabel ?? '관련 조사로 이동'}
                    </button>
                  )}
                </div>
              </>
            )}
          </div>
        )}
      </section>,
      document.body,
      )}
    </>
  )
}
