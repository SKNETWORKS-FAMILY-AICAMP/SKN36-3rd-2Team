import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from 'react'

import {
  Bot,
  LoaderCircle,
  Send,
  RefreshCw,
} from 'lucide-react'

import {
  getDetectiveConversation,
  getDetectiveGuidance,
  startDetectiveJob,
  type DetectiveConversation,
} from '../api/httpApi'
import { evidenceName, useGameStore } from '../store/gameStore'

import styles from './DetectiveOllamaChat.module.css'

const MAX_QUESTION = 300

export interface DetectiveNavigationTarget {
  locationId?: string | null
  characterId?: string | null
  actionLabel?: string | null
  toolId?: 'evidence' | 'relations' | 'statements' | 'timeline' | 'inference' | 'puzzle' | 'reconstruction' | null
}

const QUICK_QUESTIONS = [
  {
    label: '증거 검토',
    question: '현재 확보한 증거 중 중요한 내용을 분석해 주세요.',
  },
  {
    label: '진술 비교',
    question: '현재까지 확보한 진술에서 모순이나 의심스러운 부분을 찾아주세요.',
  },
  {
    label: '가설 검토',
    question: '현재 기록으로 어떤 가설을 검토할 수 있을까요?',
  },
]

function errorMessage(error: unknown): string {
  return error instanceof Error
    ? error.message
    : '동료 형사 요청에 실패했습니다.'
}

export default function DetectiveOllamaChat({
  sessionId,
}: {
  sessionId: string
}) {
  const revision = useGameStore((state) => state.session?.revision)
  const session = useGameStore((state) => state.session)
  const evidence = useGameStore((state) => state.evidence)
  const [snapshot, setSnapshot] =
    useState<DetectiveConversation | null>(null)

  const [draft, setDraft] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [readError, setReadError] = useState('')
  const [sendError, setSendError] = useState('')
  const [localTurns, setLocalTurns] = useState<Array<{
    question: string
    answer: string
    evidenceIds: string[]
  }>>([])
  const [refresh, setRefresh] = useState(0)

  const sending = useRef(false)
  const generation = useRef(0)
  const messageList = useRef<HTMLDivElement>(null)

  const turns = snapshot?.turns ?? []
  const hypotheses = snapshot?.hypotheses ?? []
  const job = snapshot?.job
  const running = job?.status === 'running'
  const failed = job?.status === 'failed'

  const available = snapshot?.enabled === true
  const canAsk = snapshot !== null && !readError
  const busy = submitting || running

  // Poll only while the detective panel is mounted.
  // Slow down polling when no inference job is running.
  useEffect(() => {
    let cancelled = false
    let timer: ReturnType<typeof setTimeout> | undefined

    async function poll() {
      let delay = 8000
      const version = generation.current

      try {
        if (sending.current) {
          delay = 1000
          return
        }

        const result = await getDetectiveConversation(sessionId)

        if (
          cancelled ||
          version !== generation.current ||
          sending.current
        ) {
          return
        }

        setSnapshot(result)
        setReadError('')

        delay = result.job?.status === 'running'
          ? 2000
          : 8000
      } catch (error) {
        if (
          !cancelled &&
          version === generation.current
        ) {
          setReadError(errorMessage(error))
        }

        delay = 5000
      } finally {
        if (!cancelled) {
          timer = setTimeout(() => void poll(), delay)
        }
      }
    }

    void poll()

    return () => {
      cancelled = true

      if (timer !== undefined) {
        clearTimeout(timer)
      }
    }
  }, [sessionId, refresh])

  const lastTurn = turns[turns.length - 1]

  useEffect(() => {
    const element = messageList.current

    if (element) {
      element.scrollTop = element.scrollHeight
    }
  }, [
    turns.length,
    localTurns.length,
    lastTurn?.question,
    lastTurn?.answer,
    job?.id,
    job?.status,
  ])

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()

    const question = draft.trim()

    if (
      sending.current ||
      busy ||
      !canAsk ||
      readError ||
      !question ||
      question.length > MAX_QUESTION
    ) {
      return
    }

    sending.current = true
    generation.current += 1

    setSubmitting(true)
    setSendError('')

    try {
      const nextJob = await startDetectiveJob(
        sessionId,
        question,
      )

      setSnapshot(previous => ({
        enabled: true,
        turns: previous?.turns ?? [],
        hypotheses: previous?.hypotheses ?? [],
        job: nextJob,
      }))

      setDraft('')
    } catch (error) {
      // Ollama 장애/비활성화 시에도 동일한 질문을 서버의 읽기 전용
      // 규칙 플래너로 처리해 다음 행동을 잃지 않게 한다.
      try {
        const fallback = await getDetectiveGuidance(sessionId, question)
        setLocalTurns(previous => [
          ...previous.slice(-19),
          {
            question,
            answer: fallback.answer,
            evidenceIds: fallback.evidenceIds,
          },
        ])
        setDraft('')
      } catch {
        setSendError(errorMessage(error))
      }
    } finally {
      sending.current = false
      setSubmitting(false)

      // Reconcile with server state even when POST fails.
      setRefresh(value => value + 1)
    }
  }

  return (
    <section
      className={styles.chatBox}
      aria-label="동료 형사 채팅"
    >
      <div className={styles.statusBar}>
        <span>AI 동료 형사</span>

        <span
          className={
            available && !readError
              ? styles.online
              : styles.offline
          }
        >
          {readError
            ? '연결 확인 필요'
            : snapshot === null
              ? '확인 중'
              : available
                ? '사용 가능'
                : '비활성화'}
        </span>
      </div>

      {!available && snapshot !== null && (
        <p className={styles.notice}>
          AI 연결을 사용할 수 없는 경우
          현재 수사 기록을 기반으로 안내합니다.
        </p>
      )}

      <div
        className={styles.messages}
        ref={messageList}
        role="log"
        aria-label="동료 형사 대화 기록"
        aria-busy={busy}
      >
        <div className={styles.assistant}>
          <strong>
            <Bot size={15} />
            동료 형사
          </strong>

          <p>
            수사관님, 무엇을 함께 조사해 볼까요?
            확보한 증거와 진술을 바탕으로 함께 추리해 보겠습니다.
          </p>
        </div>

        {turns.map((turn, index) => (
          <div
            key={`${index}:${turn.question}`}
            className={styles.turn}
          >
            <div className={styles.user}>
              <strong>수사관</strong>
              <p>{turn.question}</p>
            </div>

            <div className={styles.assistant}>
              <strong>
                <Bot size={15} />
                동료 형사
              </strong>

              <p>{turn.answer}</p>

              {turn.evidenceIds.length > 0 && (
                <small className={styles.sources}>
                  참고 기록: {turn.evidenceIds.map((id) => evidenceName(id, evidence, session)).join(', ')}
                </small>
              )}
            </div>
          </div>
        ))}

        {localTurns.map((turn, index) => (
          <div key={`local:${index}`} className={styles.turn}>
            <div className={styles.user}>
              <strong>수사관</strong>
              <p>{turn.question}</p>
            </div>
            <div className={styles.assistant}>
              <strong><Bot size={15} /> 동료 형사</strong>
              <p>{turn.answer}</p>
              {turn.evidenceIds.length > 0 && (
                <small className={styles.sources}>
                  참고 기록: {turn.evidenceIds.join(', ')}
                </small>
              )}
              <small className={styles.sources}>
                임시 안내 · 서버 대화 기록에는 저장되지 않습니다.
              </small>
            </div>
          </div>
        ))}

        {(running || failed) && job && (
          <div className={styles.turn}>
            <div className={styles.user}>
              <strong>수사관</strong>
              <p>{job.question}</p>
            </div>

            {running ? (
              <div
                className={styles.assistant}
                role="status"
              >
                <strong>
                  <LoaderCircle
                    size={15}
                    className={styles.spinner}
                  />
                  수사 기록 분석 중
                </strong>

                <p>
                  확보한 증거와 이전 대화를 검토하고 있습니다.
                </p>
              </div>
            ) : (
              <div className={styles.error} role="alert">
                <p>{job.error ?? '답변 생성에 실패했습니다.'}</p>

                <button
                  type="button"
                  className="btn btn--sm"
                  onClick={() => setDraft(job.question)}
                  disabled={busy || !canAsk}
                >
                  질문 다시 작성
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {readError && (
        <div className={styles.error} role="alert">
          <p>{readError}</p>

          <button
            type="button"
            className="btn btn--sm"
            onClick={() => setRefresh(value => value + 1)}
          >
            <RefreshCw size={14} />
            연결 다시 확인
          </button>
        </div>
      )}

      {sendError && (
        <p className={styles.error} role="alert">
          {sendError}
        </p>
      )}

      <div className={styles.quickQuestions}>
        <button
          type="button"
          className="btn btn--sm"
          disabled={busy || !canAsk}
          onClick={() => setLocalTurns(previous => [
            ...previous.slice(-19),
            {
              question: '현재 가설 목록',
              answer: hypotheses.length
                ? hypotheses.map(item =>
                    `가설 ${item.id} (미검증): ${item.text}`
                  ).join('\n\n')
                : '현재 등록된 공동 수사 가설이 없습니다.',
              evidenceIds: [],
            },
          ])}
        >
          가설 목록
        </button>

        {QUICK_QUESTIONS.map(item => (
          <button
            key={item.label}
            type="button"
            className="btn btn--sm"
            disabled={busy || !available || Boolean(readError)}
            onClick={() => setDraft(item.question)}
          >
            {item.label}
          </button>
        ))}
      </div>

      <form className={styles.composer} onSubmit={send}>
        <textarea
          value={draft}
          rows={2}
          maxLength={MAX_QUESTION}
          aria-label="동료 형사에게 질문"
          placeholder="동료 형사에게 질문하기..."
          disabled={busy || !canAsk}
          onChange={event => setDraft(event.target.value)}
          onKeyDown={event => {
            if (
              event.key === 'Enter' &&
              !event.shiftKey &&
              !event.nativeEvent.isComposing
            ) {
              event.preventDefault()
              event.currentTarget.form?.requestSubmit()
            }
          }}
        />

        <div className={styles.composerFooter}>
          <small>{draft.length}/{MAX_QUESTION}</small>

          <button
            type="submit"
            className="btn btn--primary"
            aria-label="질문 전송"
            disabled={
              busy ||
              !canAsk ||
              Boolean(readError) ||
              !draft.trim()
            }
          >
            {busy ? (
              <LoaderCircle
                size={16}
                className={styles.spinner}
              />
            ) : (
              <Send size={16} />
            )}

            {busy ? '분석 중' : '전송'}
          </button>
        </div>
      </form>

      <small className={styles.disclaimer}>
        동료 형사는 사건의 정답을 제공받지 않으며, 가설은 추가 검증이 필요합니다.
      </small>
    </section>
  )
}
