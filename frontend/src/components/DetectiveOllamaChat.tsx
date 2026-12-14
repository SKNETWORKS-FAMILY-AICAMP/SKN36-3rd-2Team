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
  type DetectiveGuidance,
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
  onNavigate,
}: {
  sessionId: string
  onNavigate?: (target: DetectiveNavigationTarget) => void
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
  const [ruleGuidance, setRuleGuidance] = useState<DetectiveGuidance | null>(null)
  const [guidanceError, setGuidanceError] = useState('')
  const [guidanceRetry, setGuidanceRetry] = useState(0)
  const [hintLevel, setHintLevel] = useState(1)
  const [refresh, setRefresh] = useState(0)

  const sending = useRef(false)
  const generation = useRef(0)
  const guidanceKey = useRef('')
  const guidanceRequest = useRef(0)
  const messageList = useRef<HTMLDivElement>(null)

  const turns = snapshot?.turns ?? []
  const hypotheses = snapshot?.hypotheses ?? []
  const job = snapshot?.job
  const running = job?.status === 'running'
  const failed = job?.status === 'failed'

  const available = snapshot?.enabled === true
  const canAsk = snapshot !== null && !readError
  const busy = submitting || running

  useEffect(() => {
    setRuleGuidance(null)
    setGuidanceError('')
    setHintLevel(1)
    guidanceKey.current = ''
  }, [sessionId])

  // 규칙 기반 진행 안내는 LLM 대화와 독립적으로 현재 revision마다 한 번만
  // 조회한다. 조사 이벤트로 revision이 바뀌면 이전 안내를 폐기한다.
  useEffect(() => {
    if (!sessionId || revision === undefined) return
    const key = `${sessionId}:${revision}`
    if (guidanceKey.current === key && guidanceRetry === 0) return

    guidanceKey.current = key
    const requestId = ++guidanceRequest.current
    let active = true
    setRuleGuidance(null)
    setGuidanceError('')
    setHintLevel(1)

    void getDetectiveGuidance(sessionId, '다음조사행동을추천해줘')
      .then((result) => {
        if (!active || requestId !== guidanceRequest.current) return
        setRuleGuidance(result)
      })
      .catch((error: unknown) => {
        if (!active || requestId !== guidanceRequest.current) return
        guidanceKey.current = ''
        setGuidanceError(errorMessage(error))
      })

    return () => { active = false }
  }, [sessionId, revision, guidanceRetry])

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
        setRuleGuidance(fallback)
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

  const guidanceParagraphs = (ruleGuidance?.answer ?? '')
    .split(/\n\s*\n/)
    .map((part) => part.trim())
    .filter(Boolean)
  const guidanceTarget = ruleGuidance?.nextCharacterId
    ? '현재 공개된 관련 인물의 면담과 자료 제시를 확인하세요.'
    : ruleGuidance?.nextToolId === 'evidence'
      ? '확보한 자료를 증거 비교 화면에서 검토하세요.'
      : ruleGuidance?.nextLocationId
        ? '현재 공개된 조사 장소에서 다음 행동을 확인하세요.'
        : ruleGuidance?.revisitChapter
          ? `${ruleGuidance.revisitChapter} 재방문에서 남은 필수 조사를 확인하세요.`
          : '현재 공개된 기록과 목표 상태를 다시 확인하세요.'
  const navigationTarget = ruleGuidance && (ruleGuidance.nextLocationId || ruleGuidance.nextCharacterId || ruleGuidance.nextToolId)
    ? {
        locationId: ruleGuidance.nextLocationId,
        characterId: ruleGuidance.nextCharacterId,
        actionLabel: ruleGuidance.nextActionLabel,
        toolId: ruleGuidance.nextToolId,
      }
    : ruleGuidance?.targetChapter === 'CH04' && ruleGuidance.chapterReady
      ? { toolId: 'reconstruction' as const }
    : null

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
            수사관님, 저도 아직 이 사건에 대해 아는 것이 없습니다.
            증거와 진술을 하나씩 살펴보면서 함께 추리해 보시죠.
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

      {(ruleGuidance || guidanceError) && (
        <section className={styles.guidance} aria-label="규칙 기반 수사 안내" aria-live="polite">
          <header className={styles.guidanceHeader}>
            <strong>규칙 기반 수사 안내</strong>
            {revision !== undefined && <small>revision {revision}</small>}
          </header>
          {guidanceError ? (
            <div className={styles.error} role="alert">
              <p>{guidanceError}</p>
              <button type="button" className="btn btn--sm" onClick={() => { guidanceKey.current = ''; setGuidanceRetry((value) => value + 1) }}>안내 다시 확인</button>
            </div>
          ) : ruleGuidance && (
            <>
              <div className={styles.guidanceFacts}>
                <div><small>현재 목표</small><p>{guidanceParagraphs[0] ?? '현재 공개된 목표를 확인하세요.'}</p></div>
                <div><small>CH04 준비 상태</small><p>{ruleGuidance.targetChapter === 'CH04'
                  ? ruleGuidance.chapterReady
                    ? '최종 추리 단계로 이동할 준비가 되었습니다.'
                    : (ruleGuidance.chapterBlockers ?? []).join(' ') || '남은 필수 조사를 확인하세요.'
                  : '현재 챕터의 필수 조사를 진행 중입니다.'}</p></div>
              </div>
              <div className={styles.hintLevels}>
                <div className={styles.hintLevel}><span>1 · 조사 방향</span><p>{guidanceParagraphs[1] ?? '현재 확보한 기록의 흐름과 목표를 다시 비교해 보세요.'}</p></div>
                {hintLevel >= 2 && <div className={styles.hintLevel}><span>2 · 조사 대상</span><p>{guidanceTarget}</p></div>}
                {hintLevel >= 3 && <div className={styles.hintLevel}><span>3 · 구체적 행동</span><p>{ruleGuidance.answer}</p></div>}
              </div>
              <div className={styles.guidanceActions}>
                {hintLevel < 2 && <button type="button" className="btn btn--sm" onClick={() => setHintLevel(2)}>조사 대상 힌트 보기</button>}
                {hintLevel === 2 && <button type="button" className="btn btn--sm" onClick={() => setHintLevel(3)}>구체적 행동 보기</button>}
                {hintLevel >= 3 && onNavigate && navigationTarget && <button type="button" className="btn btn--sm btn--primary" onClick={() => onNavigate(navigationTarget)}>
                  {ruleGuidance.nextCharacterId
                    ? `${ruleGuidance.nextActionLabel ?? '관련 면담'}으로 이동`
                    : navigationTarget.toolId === 'reconstruction'
                      ? '사건 재구성 열기'
                    : ruleGuidance.nextToolId === 'evidence'
                      ? '증거 비교 화면 열기'
                      : `${ruleGuidance.nextActionLabel ?? '다음 조사 장소'} 보기`}
                </button>}
                {ruleGuidance.revisitChapter && <p className={styles.guidanceNote}>다음 필수 조사는 {ruleGuidance.revisitChapter} 재방문에서 이어집니다. 챕터 이동 메뉴에서 직접 선택하세요.</p>}
              </div>
            </>
          )}
        </section>
      )}

      <details className={styles.hypothesisPanel}>
        <summary>
          공동 수사 가설 ({hypotheses.length}/8)
        </summary>

        <p className={styles.hypothesisNotice}>
          가설은 확인된 사실이 아닙니다.
          새로운 증거가 확보되면 다시 검토해 주세요.
        </p>

        {hypotheses.length === 0 && (
          <p className={styles.hypothesisNotice}>
            아직 함께 검토 중인 가설이 없습니다.
          </p>
        )}

        {hypotheses.map(item => (
          <article
            key={item.id}
            className={styles.hypothesisCard}
          >
            <header>
              <strong>가설 {item.id}</strong>
              <small>미검증</small>
            </header>

            <p>{item.text}</p>

            <div className={styles.hypothesisActions}>
              <button
                type="button"
                className="btn btn--sm"
                disabled={busy || !available || Boolean(readError)}
                onClick={() => setDraft(
                  `가설 ${item.id}을 현재 증거로 검토해 주세요.`
                )}
              >
                검토
              </button>

              <button
                type="button"
                className="btn btn--sm"
                disabled={busy || !available || Boolean(readError)}
                onClick={() => setDraft(
                  `가설 수정 ${item.id}: ${item.text}`
                )}
              >
                수정
              </button>

              <button
                type="button"
                className="btn btn--sm"
                disabled={busy || !available || Boolean(readError)}
                onClick={() => setDraft(
                  `가설 철회 ${item.id}`
                )}
              >
                철회
              </button>
            </div>
          </article>
        ))}

        <button
          type="button"
          className="btn btn--sm"
          disabled={
            busy ||
            !available ||
            Boolean(readError) ||
            hypotheses.length >= 8
          }
          onClick={() => setDraft('가설: ')}
        >
          + 새로운 가설
        </button>
      </details>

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
