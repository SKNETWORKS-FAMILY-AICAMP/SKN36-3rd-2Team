import { useEffect, useId, useRef, useState } from 'react'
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
}

export default function InvestigationGoal({
  sessionId,
  onNavigate,
}: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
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
    .split(/\\n\\s*\\n/)
    .map(text => text.trim())
    .filter(Boolean)

  const currentGoal = (paragraphs[0] ?? '현재 공개된 목표를 확인하세요.')
    .split('\\n')[0]
    .replace(/^현재 목표\\s*[:：]\\s*/, '')

  const direction = paragraphs[1]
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

  const close = () => dialog.current?.close()

  return (
    <>
      <button
        type="button"
        className="btn btn--sm"
        aria-label="현재 수사 목표 열기"
        aria-haspopup="dialog"
        onClick={() => {
          setSnapshot(null)
          setFailure(null)
          setStep(0)
          setOpen(true)
          dialog.current?.showModal()
        }}
      >
        <Target size={16} />
        <span className={styles.buttonLabel}>목표</span>
      </button>

      <dialog
        ref={dialog}
        className={styles.dialog}
        aria-labelledby={titleId}
        onClose={() => setOpen(false)}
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
      </dialog>
    </>
  )
}
