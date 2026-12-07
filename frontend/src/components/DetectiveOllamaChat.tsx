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
  startDetectiveJob,
  type DetectiveConversation,
} from '../api/httpApi'

import styles from './DetectiveOllamaChat.module.css'

const MAX_QUESTION = 300

const QUICK_QUESTIONS = [
  {
    label: '증거 분석',
    question: '현재 확보한 증거 중 중요한 내용을 분석해 주세요.',
  },
  {
    label: '진술 비교',
    question: '현재까지 확보한 진술에서 모순이나 의심스러운 부분을 찾아주세요.',
  },
  {
    label: '다음 수사',
    question: '현재 확보한 증거를 바탕으로 다음 수사를 추천해 주세요.',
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
  const [snapshot, setSnapshot] =
    useState<DetectiveConversation | null>(null)

  const [draft, setDraft] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [readError, setReadError] = useState('')
  const [sendError, setSendError] = useState('')
  const [refresh, setRefresh] = useState(0)

  const sending = useRef(false)
  const generation = useRef(0)
  const messageList = useRef<HTMLDivElement>(null)

  const turns = snapshot?.turns ?? []
  const job = snapshot?.job
  const running = job?.status === 'running'
  const failed = job?.status === 'failed'

  const available = snapshot?.enabled === true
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
      !available ||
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
        job: nextJob,
      }))

      setDraft('')
    } catch (error) {
      setSendError(errorMessage(error))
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
        <span>Qwen3 1.7B · Ollama</span>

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
          현재 게임 내 AI 동료 형사가 비활성화되어 있습니다.
          외부 AI 연동 기능은 계속 사용할 수 있습니다.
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
            수사관님, 확보하신 증거와 진술을 함께
            분석하겠습니다. 무엇이 궁금하신가요?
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
                  참고 기록: {turn.evidenceIds.join(', ')}
                </small>
              )}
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
                  disabled={busy || !available}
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
          disabled={busy || !available || Boolean(readError)}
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
              !available ||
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
        AI 추론은 실제 사건 정답과 다를 수 있습니다.
      </small>
    </section>
  )
}
