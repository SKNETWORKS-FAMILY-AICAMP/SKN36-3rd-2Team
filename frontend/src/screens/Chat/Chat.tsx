
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { Navigate, useLocation, useNavigate, useParams } from 'react-router-dom'
import { AnimatePresence, motion } from 'framer-motion'
import { FileSearch, FolderSearch, Lightbulb, NotebookPen, Send, X } from 'lucide-react'

import Objective from '../../components/Objective'
import ConsentModal from '../../components/ConsentModal'
import { EvidenceCompare } from '../Evidence/EvidenceParts'
import type { EmbedProps } from '../embed'
import TopNav from '../../components/TopNav'
import Toasts from '../../components/Toasts'
import CharacterPortrait from '../../components/CharacterPortrait'
import TypingText from '../../components/TypingText'

import { MEETING_BG, NPC_PUBLIC } from '../../data/characters'
import { evidenceName, useGameStore } from '../../store/gameStore'
import { MAX_DRAFT, useChatStore } from '../../store/chatStore'
import { useNoteStore } from '../../store/noteStore'
import { api } from '../../api/client'
import { ApiHttpError, SERVER_PRESENT_MAX } from '../../api/httpApi'
import { inspectLegacyEvidence, investigateWithNpc, listLegacyEvidence, progressErrorText } from '../../api/progressApi'
import { getNpcActions, type NpcActionAccessResponse } from '../../api/locationApi'
import { NPC_ACTIONS } from '../../data/npcActions'
import { evidencePhoto } from '../../data/evidenceImages'

import type { AvailableEvidence, Message } from '../../api/types'
import styles from './Chat.module.css'
/** 제시할 증거 칸의 작은 사진. 못 불러오면 숨긴다 */
function ChipThumb({ src }: { src: string }) {
  const [failed, setFailed] = useState(false)
  if (failed) return null
  return <img className={styles.chipThumb} src={src} alt="" loading="lazy" draggable={false} onError={() => setFailed(true)} />
}

const EMPTY: never[] = []
// 타이핑 효과를 이미 보여 준 답변 (다른 인물에게 갔다 돌아와도 다시 재생하지 않음)
const typed = new WeakSet<Message>()

// Issue #59: NPC 대화 입력 최대 길이
const MAX_MESSAGE_LENGTH = 200
const CONSENT_DECLINED_KEY = 'serin-consent-declined'

function actionAvailability(data: NpcActionAccessResponse, actionId: string) {
  return data.actions.find((action) => action.actionId === actionId)
}

export default function Chat({
  embedded = false,
  npcId: npcProp,
  onNpcSelect,
  partnerPanel,
  officialInterview,
}: EmbedProps & {
  npcId?: string
  partnerPanel?: ReactNode
  officialInterview?: { onComplete: () => Promise<void>; busy: boolean; completed: boolean }
} = {}) {
  const params = useParams()
  const npcId = npcProp ?? params.npcId
  const navigate = useNavigate()
  const { search } = useLocation()
  // 인물 이동: 통합 화면이면 Play에 맡기고, 독립 화면이면 주소를 바꾼다
  const selectNpc = (id: string) => (onNpcSelect ? onNpcSelect(id) : navigate({ pathname: `/chat/${id}`, search }))

  const session = useGameStore((s) => s.session)
  const ensure = useGameStore((s) => s.ensureSession)
  const evidence = useGameStore((s) => s.evidence)
  const label = (id: string) => evidenceName(id, evidence, session)
  const loadEvidence = useGameStore((s) => s.loadEvidence)

  const messages = useChatStore(
    (s) => (npcId ? s.messages[npcId] ?? EMPTY : EMPTY),
  )

  // 가장 최근 인물 대사(통합 화면에서 강조)
  const lastNpcIdx = embedded ? messages.map((m) => m.role).lastIndexOf('npc') : -1
  const allMessages = useChatStore((s) => s.messages)
  const typing = useChatStore((s) => s.typing)
  const historyLoadState = useChatStore(
    (s) => (npcId ? s.loadState[npcId] ?? 'idle' : 'loaded'),
  )
  const error = useChatStore((s) => s.error)
  const load = useChatStore((s) => s.load)
  const retry = useChatStore((s) => s.retry)
  // 인물이나 챕터가 바뀌면 이전 면담 오류 문구를 지운다(오류는 인물 구분 없이 하나로 저장됨)
  const currentChapter = useGameStore((s) => s.session?.currentChapter)
  useEffect(() => {
    useChatStore.setState({ error: null, canRetry: false })
  }, [npcId, currentChapter])
  const canRetry = useChatStore((s) => s.canRetry)
  const send = useChatStore((s) => s.send)
  // 진술 저장: 메시지 id는 새로고침하면 바뀌므로 인물+내용으로 구분한다
  const statements = useNoteStore((s) => s.statements)
  const toggleStatement = useNoteStore((s) => s.toggleStatement)
  const savedIds = useMemo(() => new Set(statements.map((s) => s.id)), [statements])
  // 진술 저장/취소 직후 버튼 옆에 잠깐 보여 줄 안내
  const [saveFlash, setSaveFlash] = useState<{ id: string; text: string } | null>(null)
  useEffect(() => {
    if (!saveFlash) return
    const timer = setTimeout(() => setSaveFlash(null), 2000)
    return () => clearTimeout(timer)
  }, [saveFlash])
  const saveStatement = (owner: string, text: string, question?: string) => {
    const id = `${owner}:${text}`
    const wasSaved = savedIds.has(id)
    toggleStatement({ id, npcId: owner, text, question })
    setSaveFlash({ id, text: wasSaved ? '저장을 취소했습니다' : '수사 기록 「저장한 진술」에 담았습니다' })
  }
  const present = useChatStore((s) => s.present)

  const [text, setText] = useState('')
  // 불러온 대화 안에서 찾기(서버 검색 아님). 맞는 말풍선만 남긴다
  const [findText, setFindText] = useState('')
  const fq = findText.trim().toLowerCase()
  const hits = fq ? messages.filter((m) => m.text.toLowerCase().includes(fq)).length : 0
  useEffect(() => { setFindText('') }, [npcId])
  const [pickOpen, setPickOpen] = useState(false)
  // 고르는 창 안 「나란히 보기」(증거 2개를 좌우로)
  const [sideBySide, setSideBySide] = useState(false)
  // 이미 2개를 골랐는데 3번째를 누르면 보여 주는 안내
  const [pickNotice, setPickNotice] = useState('')
  const closePick = () => { setPickOpen(false); setSideBySide(false); setPickNotice('') }
  // 제시할 증거(칩, 최대 2개): 입력창 위에 표시되고, 다음 전송 때 질문과 함께 보낸다
  const draft = useChatStore((s) => s.draft)
  const { addDraft, removeDraft, clearDraft } = useChatStore.getState()
  const overServer = draft.length > SERVER_PRESENT_MAX
  // 면담 중 자료 확인: 그 인물·챕터일 때만 버튼을 보이고, 받을 수 있는지는 서버가 정한다
  const npcAction = npcId ? NPC_ACTIONS[npcId] : undefined
  const [npcActionAccess, setNpcActionAccess] = useState<{
    sessionId: string
    npcId: string
    chapter: string
    revision: number
    available: boolean
  } | null>(null)
  useEffect(() => {
    setNpcActionAccess(null)
    if (
      !session ||
      !npcId ||
      !npcAction ||
      session.phase !== 'INVESTIGATION' ||
      session.currentChapter !== npcAction.chapter
    ) return

    let alive = true
    // 인물 전환과 revision 갱신이 연속으로 일어날 때 오래된 응답이
    // 새 화면의 버튼을 되살리지 않도록 짧게 묶고 현재 상태를 확인한다.
    const timer = window.setTimeout(() => {
      void getNpcActions(session.sessionId)
        .then((data) => {
          const current = useGameStore.getState().session
          if (
            !alive ||
            !current ||
            current.sessionId !== session.sessionId ||
            current.currentChapter !== session.currentChapter ||
            current.revision !== session.revision ||
            data.currentChapter !== session.currentChapter ||
            data.revision !== session.revision
          ) return
          const access = actionAvailability(data, npcAction.actionId)
          setNpcActionAccess({
            sessionId: session.sessionId,
            npcId,
            chapter: session.currentChapter,
            revision: session.revision,
            available: access?.available === true,
          })
        })
        .catch(() => {
          // 접근 조회 실패 시 행동 버튼을 노출하지 않는다.
        })
    }, 250)

    return () => {
      alive = false
      window.clearTimeout(timer)
    }
  }, [session?.sessionId, session?.phase, session?.currentChapter, session?.revision, npcId, npcAction?.actionId, npcAction?.chapter])
  const showNpcAction = Boolean(
    npcAction &&
    session &&
    npcActionAccess?.available &&
    npcActionAccess.sessionId === session.sessionId &&
    npcActionAccess.npcId === npcId &&
    npcActionAccess.chapter === session.currentChapter &&
    npcActionAccess.revision === session.revision,
  )
  const [actionBusy, setActionBusy] = useState(false)
  const [actionMsg, setActionMsg] = useState<string | null>(null)
  useEffect(() => setActionMsg(null), [npcId])
  const checkNpcAction = async () => {
    if (!session || !npcId || !npcAction || actionBusy) return
    setActionBusy(true); setActionMsg(null)
    try {
      const r = await investigateWithNpc(session.sessionId, npcId, npcAction.actionId)
      await useGameStore.getState().handleEvents(r.created ? [{ type: 'evidence_found', id: r.evidenceId }] : [])
      setActionMsg(r.created ? '새 자료를 확보했습니다. 증거함에서 확인하세요.' : '이미 확보한 자료입니다.')
    } catch (e) {
      setActionMsg(progressErrorText(e))
    } finally {
      // 인물 선택으로 revision이 바뀌었으므로 성공·실패 모두 상태를 다시 받는다
      await useGameStore.getState().refresh().catch(() => undefined)
      setActionBusy(false)
    }
  }
  // 레거시 증거: 인물·실제 면담 응답·보유 증거·revision이 바뀔 때마다
  // 서버의 제시 이력 기준으로 받을 수 있는 증거를 묻는다.
  const [legacy, setLegacy] = useState<{ revision: number; ids: string[] } | null>(null)
  const [legacyBusy, setLegacyBusy] = useState(false)
  const foundCount = session?.foundEvidence.length ?? 0
  useEffect(() => {
    setLegacy(null)
    if (
      !session ||
      !npcId ||
      session.phase !== 'INVESTIGATION' ||
      typing !== null
    ) return
    let alive = true
    // 인물 전환·면담 응답 직후에는 서버 revision이 바뀔 수 있으므로,
    // 0.4초 멈춘 뒤 현재 snapshot을 기준으로만 조회한다. 첨부 대기
    // 목록은 실제 제시 이력이 아니므로 조회 조건에 포함하지 않는다.
    const timer = window.setTimeout(() => listLegacyEvidence(session.sessionId, npcId)
      .then((r) => {
        const current = useGameStore.getState().session
        if (
          !alive ||
          !current ||
          current.sessionId !== session.sessionId ||
          current.currentChapter !== session.currentChapter ||
          current.activeCharacterId !== npcId ||
          r.revision !== current.revision
        ) {
          // NPC 선택 POST 또는 면담 응답이 먼저 revision을 바꾼 경우
          // 이전 목록을 화면에 적용하지 않고 최신 상태를 다시 받는다.
          if (alive) void useGameStore.getState().refresh().catch(() => undefined)
          return
        }
        // 같은 증거가 여러 승인 경로에서 반환되더라도 지급 버튼은 하나만 둔다.
        // 서로 다른 evidenceId는 각각의 정상 획득 경로이므로 유지한다.
        setLegacy({
          revision: r.revision,
          ids: Array.from(new Set(r.items.map((i) => i.evidenceId))),
        })
      })
      .catch((error) => {
        if (!alive) return
        setLegacy(null)
        if (error instanceof ApiHttpError && [409, 429, 503].includes(error.status)) {
          setActionMsg(progressErrorText(error))
        }
      }), 400)
    return () => { alive = false; window.clearTimeout(timer) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [session?.sessionId, session?.phase, session?.currentChapter, session?.revision, session?.activeCharacterId, npcId, foundCount, typing])
  const takeLegacy = async (evidenceId: string) => {
    if (!session || !legacy || legacyBusy) return
    setLegacyBusy(true); setActionMsg(null)
    try {
      const fresh = await listLegacyEvidence(session.sessionId, npcId!)
      const r = await inspectLegacyEvidence(session.sessionId, evidenceId, fresh.revision)
      await useGameStore.getState().handleEvents(r.created ? [{ type: 'evidence_found', id: r.evidenceId }] : [])
      setActionMsg(r.created ? '새 자료를 확보했습니다. 증거함에서 확인하세요.' : '이미 확보한 자료입니다.')
    } catch (e) {
      setActionMsg(progressErrorText(e))
    } finally {
      await useGameStore.getState().refresh().catch(() => undefined)
      setLegacyBusy(false)
    }
  }

  // 열람 동의: 서버가 동의 가능하다고 하고, 아직 동의·거절하지 않았을 때만 띄운다. 거절은 이번 게임(세션) 동안 기억한다
  const refresh = useGameStore((s) => s.refresh)
  const [declinedSid, setDeclinedSid] = useState<string | null>(() => {
    try { return localStorage.getItem(CONSENT_DECLINED_KEY) } catch { return null }
  })
  const [consentBusy, setConsentBusy] = useState(false)
  const [consentError, setConsentError] = useState<string | null>(null)
  const consentOpen = !!session?.consentAvailable && !session.consentGranted && declinedSid !== session.sessionId
  const declineConsent = () => {
    if (!session) return
    try { localStorage.setItem(CONSENT_DECLINED_KEY, session.sessionId) } catch { /* ignore */ }
    setDeclinedSid(session.sessionId)
  }
  const agreeConsent = async () => {
    if (!session || consentBusy) return
    setConsentBusy(true)
    setConsentError(null)
    try {
      await api.giveConsent(session.sessionId)
      await refresh()
    } catch (error) {
      if (error instanceof ApiHttpError && error.status === 409) {
        await refresh().catch(() => undefined)
        setConsentError('지금은 동의할 수 없는 상태입니다. 게임 상태를 다시 불러왔습니다.')
      } else {
        setConsentError('동의를 저장하지 못했습니다. 잠시 후 다시 눌러 주세요.')
      }
    } finally {
      setConsentBusy(false)
    }
  }
  // 힌트 1단계: 서버가 준 문장을 입력창 위에 보여 준다
  const [hint, setHint] = useState<{ text: string; error?: boolean } | null>(null)
  const [hintBusy, setHintBusy] = useState(false)
  const askHint = async () => {
    if (!session || hintBusy) return
    setHintBusy(true)
    const fail = { text: '지금은 힌트를 볼 수 없습니다. 조사 중일 때 다시 눌러 보세요.', error: true }
    try {
      const text = await api.getHint(session.sessionId)
      setHint(text ? { text } : fail)
    } catch (error) {
      // 준비 중(503)·연결 실패·조사 단계 아님을 구분해 안내한다
      if (error instanceof ApiHttpError && error.status === 503) setHint({ text: '힌트 기능을 준비 중입니다. 잠시 후 다시 눌러 보세요.', error: true })
      else if (!(error instanceof ApiHttpError)) setHint({ text: error instanceof Error ? error.message : fail.text, error: true })
      else setHint(fail)
    } finally {
      setHintBusy(false)
    }
  }
  const [available, setAvailable] = useState<AvailableEvidence[]>([])
  const legacyEvidenceIds = useMemo(
    () => new Set(legacy?.ids ?? []),
    [legacy?.ids],
  )
  // E01~E10이 일반 available API와 legacy API 양쪽에 보이는 릴리즈에서는
  // 실제 지급 경로가 더 엄격한 legacy 버튼을 대표로 표시해 중복을 막는다.
  // legacy 조회가 실패한 경우에는 일반 경로를 숨기지 않는다.
  const visibleAvailable = useMemo(
    () => legacy
      ? available.filter((item) => !legacyEvidenceIds.has(item.evidenceId))
      : available,
    [available, legacy, legacyEvidenceIds],
  )
  const [collecting, setCollecting] = useState<string | null>(null)
  const collectingRef = useRef(false)
  const [collectError, setCollectError] = useState<string | null>(null)

  const listRef = useRef<HTMLDivElement>(null)

  // ============================================================
  // 세션 및 대화 기록 로딩
  // ============================================================

  useEffect(() => {
    void ensure()
  }, [ensure])

  const sid = session?.sessionId

  useEffect(() => {
    if (sid && npcId) {
      void load(npcId)
    }
  }, [sid, npcId, load])

  // 인물을 바꾸면 골라 둔 증거를 지운다 (다른 인물에게 잘못 제시되지 않게)
  const pickedFor = useRef(npcId)
  useEffect(() => {
    // 처음 인물이 정해질 때(화면 진입)는 비우지 않는다: 증거 화면 「이 증거로 질문」으로 붙인 칩 유지
    if (pickedFor.current && pickedFor.current !== npcId) clearDraft()
    pickedFor.current = npcId
  }, [npcId, clearDraft])

  // 다른 인물과의 대화 여부를 미리 불러옵니다.
  useEffect(() => {
    if (sid && npcId && session?.unlockedNpcs.includes(npcId)) {
      try { localStorage.setItem('serin-last-room', JSON.stringify({ sid, npcId })) } catch { /* optional persistence */ }
    }
  }, [sid, npcId, session])

  function lastRoom() {
    try {
      const room = JSON.parse(localStorage.getItem('serin-last-room') ?? 'null')
      if (room?.sid === sid && unlocked.includes(room.npcId)) return room.npcId
    } catch { /* use first available room */ }
    return unlocked[0] ?? 'C01'
  }

  const unlockedKey = session?.unlockedNpcs.join()

  useEffect(() => {
    if (!sid) return

    session?.unlockedNpcs.forEach((id) => {
      if (id !== npcId) {
        void load(id)
      }
    })

    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sid, unlockedKey])

  // 새 메시지가 생기면 스크롤을 아래로 이동합니다.
  useEffect(() => {
    const element = listRef.current

    if (element) {
      element.scrollTo({
        top: element.scrollHeight,
        behavior: 'smooth',
      })
    }
}, [messages.length, typing, error])

  // ============================================================
  // 확보 가능한 증거 조회
  // ============================================================

  const activeRevision = session?.revision
  const activeNpcId = session?.activeCharacterId

  useEffect(() => {
    if (
      !sid ||
      !npcId ||
      session?.phase !== 'INVESTIGATION' ||
      activeNpcId !== npcId
    ) {
      setAvailable([])
      return
    }

    let active = true

    api.getAvailableEvidence(sid)
      .then((items) => {
        if (active) {
          setAvailable(items)
        }
      })
      .catch(() => {
        if (active) {
          setAvailable([])
        }
      })

    return () => {
      active = false
    }
  }, [
    sid,
    npcId,
    activeRevision,
    activeNpcId,
    session?.phase,
  ])

  // ============================================================
  // 증거 확보
  // ============================================================

  const collect = async (evidenceId: string) => {
    if (!sid || typing !== null || collectingRef.current) {
      return
    }

    collectingRef.current = true
    setCollecting(evidenceId)
    setCollectError(null)

    try {
      const events = await api.collectEvidence(
        sid,
        evidenceId,
      )

      await useGameStore.getState().handleEvents(events)

      setAvailable(
        await api.getAvailableEvidence(sid),
      )
    } catch (error) {
      // 중복 요청으로 증거가 두 번 처리되지 않도록 합니다.
      try {
        await useGameStore.getState().refresh()
      } catch {
        // 기존 상태 유지
      }

      setCollectError(
        error instanceof Error
          ? error.message
          : '증거 확보에 실패했습니다.',
      )
    } finally {
      collectingRef.current = false
      setCollecting(null)
    }
  }

  // ============================================================
  // 현재 NPC 및 대화 상태
  // ============================================================

  const unlocked = session?.unlockedNpcs ?? []

  const npc = useMemo(
    () => NPC_PUBLIC.find((n) => n.id === npcId),
    [npcId],
  )

  // 통합 화면에서 인물이 없거나 아직 못 만나는 인물이면, 주소 이동 대신 마지막(또는 첫) 인물을 Play에 알린다
  const roomInvalid = !npcId || !npc || (!!session && !unlocked.includes(npcId))
  useEffect(() => {
    if (embedded && session && roomInvalid) onNpcSelect?.(lastRoom())
  }, [embedded, session, roomInvalid])

  if (embedded && roomInvalid) return <Shell embedded />

  if (!npcId) {
    return session ? (
      <Navigate
        to={{
          pathname: `/chat/${lastRoom()}`,
          search,
        }}
        replace
      />
    ) : (
      <Shell />
    )
  }

  if (!npc) {
    return (
      <Navigate
        to={{ pathname: '/chat', search }}
        replace
      />
    )
  }

  if (session && !unlocked.includes(npcId)) {
    return (
      <Navigate
        to={{ pathname: '/chat', search }}
        replace
      />
    )
  }

  const found = session?.foundEvidence ?? []
  const busy = typing !== null || collecting !== null
  // 종료·지목 단계에서는 기록을 열람할 수만 있고 면담/증거 제시 요청은 보내지 않는다.
  const readOnly = session?.phase === 'FINISHED' || session?.phase === 'ACCUSATION'

  // ============================================================
  // Issue #59: 입력 길이 제한 및 전송 검증
  // ============================================================

  const handleTextChange = (
    value: string,
  ) => {
    // 붙여넣기로 200자를 초과하는 경우에도 제한합니다.
    setText(value.slice(0, MAX_MESSAGE_LENGTH))
  }

  const submit = () => {
    const question = text.trim()

    if (
      (!question && !draft.length) ||
      overServer ||
      question.length > MAX_MESSAGE_LENGTH ||
      busy ||
      readOnly ||
      !session
    ) {
      return
    }

    setText('')
    if (draft.length) {
      clearDraft()
      void present(npcId, draft, draft.map((id) => label(id)).join(' · '), question || undefined)
    } else {
      void send(npcId, question)
    }
  }

  return (
    <div className={`${styles.page} ${embedded ? styles.embedded : ''}`} style={{ backgroundImage: embedded ? `linear-gradient(rgba(10,9,8,.2), rgba(10,9,8,.5)), url(${MEETING_BG})` : `linear-gradient(rgba(10,9,8,.6), rgba(10,9,8,.8)), url(${MEETING_BG})` }}>
      {!embedded && <TopNav />}
      <ConsentModal open={consentOpen} busy={consentBusy} error={consentError} onAgree={() => void agreeConsent()} onDecline={declineConsent} />
      {!embedded && <><Toasts /><Objective /></>}

      {/* ======================================================
          인물 선택
          ====================================================== */}

      {/* data-tutorial: 튜토리얼이 가리킬 위치. 이름은 A와 맞춘다 (interview-*) */}
      {/* 통합 화면에서는 A의 왼쪽 칸이 면담 대상을 보여 주므로 숨긴다 */}
      {!embedded && <ul
        className={styles.row}
        aria-label="인물 선택"
        data-tutorial="interview-npc-list"
      >
        {/* 지금 만날 수 있는 인물만 보여 준다 (잠긴 인물은 이름·자리 모두 숨김) */}
        {NPC_PUBLIC.filter((n) => unlocked.includes(n.id)).map((n) => {
          const active = n.id === npcId

          return (
            <li key={n.id}>
              <button
                type="button"
                disabled={readOnly || busy}
                className={`${styles.polaroid} ${active ? styles.current : ''}`}
                onClick={() => selectNpc(n.id)}
                aria-current={active}
                aria-label={n.name}
              >
                <span className={styles.photo}>
                  <CharacterPortrait id={n.id} alt="" />
                  {(allMessages[n.id]?.length ?? 0) > 0 && (
                    <i className={styles.talked} aria-label="이전 대화 있음" />
                  )}
                </span>

                <span className={styles.cap}>{n.name}</span>
              </button>
            </li>
          )
        })}
      </ul>}

      <main className={`${styles.main} ${
        embedded && partnerPanel ? styles.withPartner : ''
      }`}>
        {/* ==================================================
            NPC 프로필
            ================================================== */}

        <aside className={styles.profile} data-tutorial="interview-profile" style={embedded ? { backgroundImage: `url(${MEETING_BG})` } : undefined}>
          <div className={styles.frame}>
            <span
              className={styles.tape}
              aria-hidden="true"
            />

            <CharacterPortrait
              id={npc.id}
              alt={`${npc.name}의 사진`}
              className={styles.portrait}
              standing
            />
          </div>

          <div className={styles.info}>
            <h2 className="serif">
              {npc.name}
            </h2>

            <p className={styles.role}>
              {npc.title}
            </p>
          </div>
        </aside>

        {/* ==================================================
            NPC 대화 화면
            ================================================== */}

        <section
          className={styles.chat}
          aria-label={`${npc.name}와의 대화`}
          data-tutorial="interview-chat"
        >
          <header className={styles.chatHead}>
            <b className="serif">
              {npc.name}
            </b>

            <span>{npc.title}</span>

            {embedded ? (
              <button type="button" className={styles.latest} onClick={() => listRef.current?.scrollTo({ top: listRef.current.scrollHeight })}>
                최신 대사
              </button>
            ) : <em>
              {messages.length > 0
                ? `이전 대화 ${
                    messages.filter(
                      (message) =>
                        message.role === 'player',
                    ).length
                  }회`
                : '첫 대화'}
            </em>}
          </header>

          {messages.length > 0 && (
            <div className={styles.findBar} role="search">
              <input
                type="search"
                className={styles.findInput}
                value={findText}
                onChange={(e) => setFindText(e.target.value)}
                placeholder="이 대화에서 찾기"
                aria-label="대화 검색"
              />
              {fq && <span role="status">{hits}건</span>}
            </div>
          )}

          {/* 증거 확보 안내 */}

          {(visibleAvailable.length > 0 || collectError) && (
            <div
              className={styles.collectPanel}
              data-tutorial="interview-collect"
              role="region"
              aria-label="확보 가능한 증거"
            >
              {visibleAvailable.length > 0 && (
                <strong>
                  새로운 단서가 확인됐습니다
                </strong>
              )}

              {visibleAvailable.length > 0 && (
                <p role="status" className={styles.hint}>
                  {visibleAvailable.some((item) => item.acquiredBy === 'consent')
                    ? '열람 조건이 확인되었습니다. 아래 진술 확보 버튼으로 확인을 이어가세요.'
                    : '질문에 대한 답변과 별도로, 현재 열람 가능한 관련 자료가 있습니다. 아래 버튼에서 확인하세요.'}
                </p>
              )}

              {visibleAvailable.map((item) => (
                <button
                  type="button"
                  key={item.evidenceId}
                  className={styles.collectButton}
                  disabled={readOnly || busy}
                  onClick={() =>
                    void collect(item.evidenceId)
                  }
                >
                  <FileSearch size={15} />

                  {item.acquiredBy === 'consent'
                    ? item.name.replace(/^\s*E\d+\b\s*[·:–—-]?\s*/, '').trim() || '보호된 진술'
                    : item.name.replace(/^\s*E\d+\b\s*[·:–—-]?\s*/, '').trim() || '공개 자료'}
                  {' '}확보 (+{item.score}점)
                </button>
              ))}

              {collectError && (
                <span
                  className={styles.collectError}
                  role="alert"
                >
                  {collectError}
                </span>
              )}
            </div>
          )}

          {/* 대화 기록 */}

          <div
            className={styles.list}
            ref={listRef}
          >
            {messages.length === 0 &&
              historyLoadState === 'loading' && (
                <p
                  className={styles.hint}
                  role="status"
                >
                  대화 기록을 불러오는 중…
                </p>
              )}

            {messages.length === 0 &&
              historyLoadState === 'error' &&
              !busy && (
                <p className={styles.hint} role="alert">
                  대화 기록을 불러오지 못했습니다.
                  <button
                    type="button"
                    className="btn btn--sm"
                    onClick={() => { if (npcId) void load(npcId) }}
                  >
                    다시 불러오기
                  </button>
                </p>
              )}

            {messages.length === 0 &&
              historyLoadState === 'loaded' &&
              !busy && (
                <p className={styles.hint}>
                  {npc.name}에게 자유롭게 질문해 보세요.
                  그날의 행적, 신기범과의 관계,
                  보고 들은 것, 다른 인물에 대한 생각 등
                  무엇이든 물을 수 있습니다.
                </p>
              )}

            {fq && hits === 0 && <p className={styles.hint} role="status">「{findText.trim()}」이(가) 들어간 대화가 없습니다.</p>}

            {messages.map((message, i) => (fq && !message.text.toLowerCase().includes(fq)) ? null : (
              <div
                key={message.id}
                className={[
                  styles.msg,
                  message.role === 'player'
                    ? styles.me
                    : styles.them,
                  i === lastNpcIdx ? styles.latestMsg : '',
                ].join(' ')}
              >
                {message.role === 'npc' && (
                  <CharacterPortrait
                    id={npc.id}
                    alt=""
                    className={styles.avatar}
                  />
                )}

                <div className={styles.bubbleWrap}>
                  {(message.role === 'npc' || embedded) && (
                    <span className={styles.who}>
                      {message.role === 'npc' ? npc.name : '수사관'}
                    </span>
                  )}

                  <p className={styles.bubble}>
                    {/* 방금 도착한 인물 답변(id가 t로 시작)만 한 번 타이핑 효과 */}
                    {message.role === 'npc' && message.id.startsWith('t') && !typed.has(message) ? (
                      <TypingText
                        text={message.text}
                        onTick={() => { const el = listRef.current; if (el) el.scrollTop = el.scrollHeight }}
                        onDone={() => typed.add(message)}
                      />
                    ) : message.text}
                  </p>
                  {message.role === 'npc' && (() => {
                    const id = `${npc.id}:${message.text}`
                    const saved = savedIds.has(id)
                    return (
                      <div className={styles.saveRow}>
                        <button
                          type="button"
                          className={styles.saveBtn}
                          data-tutorial="interview-save-statement"
                          aria-pressed={saved}
                          aria-label={saved ? '진술 저장 취소' : '진술 저장'}
                          onClick={() => saveStatement(npc.id, message.text, messages[i - 1]?.role === 'player' ? messages[i - 1].text : undefined)}
                        >
                          {saved ? '저장됨 ✓' : '진술 저장'}
                        </button>
                        {saveFlash?.id === id && <span role="status">{saveFlash.text}</span>}
                      </div>
                    )
                  })()}
                </div>
              </div>
            ))}

            {/* NPC 답변 생성 중 */}

            {busy && typing === npcId && (
              <div
                className={`${styles.msg} ${styles.them}`}
              >
                <CharacterPortrait
                  id={npc.id}
                  alt=""
                  className={styles.avatar}
                />

                <div className={styles.bubbleWrap}>
                  <span className={styles.who}>
                    {npc.name}
                  </span>

                  <p
                    className={`${styles.bubble} ${styles.dots}`}
                    aria-label="답변 작성 중"
                  >
                    <i />
                    <i />
                    <i />
                  </p>
                </div>
              </div>
            )}

            {error && (
              <p
                className={styles.error}
                role="alert"
              >
                {error}

                {canRetry && (
                  <button
                    type="button"
                    className="btn btn--sm"
                    onClick={() => void retry()}
                  >
                    다시 시도
                  </button>
                )}
              </p>
            )}
          </div>

          {/* ==================================================
              메시지 입력
              ================================================== */}

          <form
            className={styles.composer}
            onSubmit={(event) => {
              event.preventDefault()
              submit()
            }}
          >
            {hint && (
              <p className={`${styles.picked} ${styles.hintBox}`} role="status" data-tutorial="interview-hint-text">
                <Lightbulb size={14} />
                <span className={hint.error ? undefined : styles.hintText}>{hint.text}</span>
                <button type="button" onClick={() => setHint(null)} aria-label="힌트 닫기"><X size={14} /></button>
              </p>
            )}
            {draft.length > 0 && (
              <div className={styles.picked} data-tutorial="interview-picked">
                <FileSearch size={14} />
                {draft.map((id, n) => {
                  const photo = evidencePhoto(session?.sessionId, id, evidence[id]?.hasPrivatePhoto)
                  return (
                    <span key={id} className={styles.chip}>
                      <i className={styles.chipNo}>{n + 1}</i>
                      {photo && <ChipThumb key={photo.thumb} src={photo.thumb} />}
                      <button type="button" className={styles.chipName} onClick={() => setPickOpen(true)} title="눌러서 증거 바꾸기">{label(id)}</button>
                      <button type="button" onClick={() => removeDraft(id)} aria-label={`${label(id)} 빼기`}><X size={12} /></button>
                    </span>
                  )
                })}
                {draft.length < MAX_DRAFT && (
                  <button type="button" className={styles.chipAdd} onClick={() => setPickOpen(true)}>＋ {draft.length + 1}번 증거 고르기</button>
                )}
                <span>{overServer ? '두 증거 함께 제시는 서버 준비 중입니다. 하나를 빼 주세요.' : '질문을 함께 적거나 그대로 보내세요.'}</span>
              </div>
            )}
            <div className={styles.actionRow}>
              <div className={styles.actionButtons}>
                <button
                  type="button"
                  className="btn"
                  onClick={() => setPickOpen(true)}
                  disabled={readOnly || busy}
                  data-tutorial="interview-present"
                >
                  <FileSearch size={16} />
                  증거 제시
                </button>
                {showNpcAction && (
                  <button type="button" className="btn" onClick={() => void checkNpcAction()} disabled={readOnly || busy || actionBusy}>
                    <FolderSearch size={16} />
                    {actionBusy ? '확인 중…' : '관련 자료 확인'}
                  </button>
                )}
                {legacy?.ids.map((id) => (
                  <button key={id} type="button" className="btn" onClick={() => void takeLegacy(id)} disabled={readOnly || busy || legacyBusy}>
                    <FolderSearch size={16} />
                    {legacyBusy ? '확인 중…' : `자료 확보${evidence[id]?.title ?? session?.evidenceNames?.[id] ? ` · ${label(id)}` : ''}`}
                  </button>
                ))}
              </div>
              {!readOnly && (showNpcAction || (legacy?.ids.length ?? 0) > 0) && (
                <p role="status" className={`${styles.hint} ${styles.actionHint}`}>
                  <span>질문 답변과 별도로 현재 확인 가능한 자료가 있습니다.</span>
                  <span>관련 자료 확인 또는 자료 확보 버튼을 이용하세요.</span>
                </p>
              )}
            </div>
            {officialInterview && (
              <button type="button" className="btn btn--primary"
                disabled={readOnly || busy || officialInterview.busy}
                onClick={() => void officialInterview.onComplete()}>
                {officialInterview.busy ? '면담 확인 중…' : officialInterview.completed ? '공식 면담 기록 다시 확인' : '학적 변경 경위 공식 면담 (진행 필수)'}
              </button>
            )}
            {actionMsg && <p className={styles.actionMsg} role="status">{actionMsg}</p>}

            {/* 통합 화면에서는 노트·힌트를 A의 상단·오른쪽 칸에서 연다 */}
            {!embedded && <><button
              type="button"
              className="btn"
              onClick={() =>
                useNoteStore.getState().setPanel(true)
              }
              data-tutorial="interview-notes"
            >
              <NotebookPen size={16} />
              추리 노트
            </button>

            <button
              type="button"
              className="btn"
              onClick={() => void askHint()}
              disabled={readOnly || hintBusy}
              data-tutorial="interview-hint"
            >
              <Lightbulb size={16} />
              {hintBusy ? '힌트 찾는 중…' : '힌트'}
            </button></>}

            {/* Issue #59: 최대 200자 입력창 */}

            {readOnly && <p className={styles.actionMsg} role="status">종료된 수사 기록은 읽기 전용입니다. 새 면담이나 증거 제시는 시작할 수 없습니다.</p>}

            <div className={styles.inputRow}>
            <div className={styles.messageField} data-tutorial="interview-input">
              <textarea
                value={text}
                readOnly={readOnly}
                rows={1}
                maxLength={MAX_MESSAGE_LENGTH}
                placeholder={embedded ? `${npc.name}에게 질문하기` : `${npc.name}에게 질문하기 (Enter 전송 · Shift+Enter 줄바꿈)`}
                onChange={(event) =>
                  handleTextChange(event.target.value)
                }
                onKeyDown={(event) => {
                  if (
                    event.key === 'Enter' &&
                    !event.shiftKey &&
                    !event.nativeEvent.isComposing
                  ) {
                    event.preventDefault()
                    submit()
                  }
                }}
                aria-label={`${npc.name}에게 질문 입력`}
                aria-describedby="npc-message-count"
              />

              <span
                id="npc-message-count"
                className={[
                  styles.charCount,
                  text.length >= MAX_MESSAGE_LENGTH
                    ? styles.charCountLimit
                    : '',
                ].join(' ')}
              >
                {text.length} / {MAX_MESSAGE_LENGTH}
              </span>
            </div>

            <button
              type="submit"
              className={`${styles.send} ${draft.length ? styles.sendPresent : ''}`}
              disabled={
                readOnly ||
                busy ||
                (!text.trim() && !draft.length) ||
                overServer ||
                text.length > MAX_MESSAGE_LENGTH
              }
              aria-label={draft.length ? `${npc.name}에게 제시` : '보내기'}
            >
              {draft.length > 0 && <span>{npc.name}에게 제시</span>}
              <Send size={18} />
            </button>
            </div>
          </form>
        </section>
        {embedded && partnerPanel && (
          <div className={styles.partnerSlot}>
            {partnerPanel}
          </div>
        )}
      </main>

      {/* ======================================================
          증거 제시 모달
          ====================================================== */}

      <AnimatePresence>
        {pickOpen && (
          <motion.div
            className={styles.backdrop}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={closePick}
          >
            <motion.div
              className={`${styles.modal} ${sideBySide ? styles.modalWide : ''}`}
              role="dialog"
              aria-label="증거 제시"
              initial={{
                y: 20,
                opacity: 0,
              }}
              animate={{
                y: 0,
                opacity: 1,
              }}
              exit={{
                y: 20,
                opacity: 0,
              }}
              onClick={(event) =>
                event.stopPropagation()
              }
            >
              <header>
                <h3 className="serif">
                  {npc.name}에게 제시할 증거
                </h3>

                <button
                  type="button"
                  onClick={closePick}
                  aria-label="닫기"
                >
                  <X size={18} />
                </button>
              </header>

              {sideBySide ? (
                <>
                  <EvidenceCompare ids={draft} />
                  <footer className={styles.modalFoot}>
                    <button type="button" className="btn" onClick={() => setSideBySide(false)}>목록으로</button>
                    <button type="button" className="btn btn--primary" onClick={closePick}>입력창에 붙이기</button>
                  </footer>
                </>
              ) : found.length === 0 ? (
                <p className={styles.none}>
                  아직 확보한 증거가 없습니다.
                  인물들에게 질문하며 단서를 찾아보세요.
                </p>
              ) : (
                <>
                  <p className={styles.none} aria-live="polite">{SERVER_PRESENT_MAX < MAX_DRAFT ? `나란히 보기는 ${MAX_DRAFT}개, 제시는 ${SERVER_PRESENT_MAX}개까지 됩니다` : `한 번에 최대 ${MAX_DRAFT}개까지 고를 수 있습니다`} · {draft.length} / {MAX_DRAFT}</p>
                  <p className={styles.none}>
                    증거를 고르면 입력창 위에 붙습니다. 먼저 한 개를 제시한 뒤,
                    필요하면 두 번째 증거를 함께 선택하세요. 모든 조합이 새로운
                    진술로 이어지는 것은 아닙니다.
                  </p>
                  {pickNotice && <p className={styles.none} role="alert">{pickNotice}</p>}
                  <ul>
                    {found.map((id) => {
                      const on = draft.includes(id)
                      return (
                        <li key={id}>
                          <button
                            type="button"
                            aria-pressed={on}
                            aria-disabled={!on && draft.length >= MAX_DRAFT}
                            onClick={() => {
                              if (on) removeDraft(id)
                              else if (!addDraft(id)) { setPickNotice(`최대 ${MAX_DRAFT}개까지 선택할 수 있습니다`); return }
                              setPickNotice('')
                            }}
                          >
                            <FileSearch size={16} />
                            <span>{label(id)}</span>
                            {on && <i className={styles.pickNo}>{draft.indexOf(id) + 1}</i>}
                          </button>
                        </li>
                      )
                    })}
                  </ul>
                  <footer className={styles.modalFoot}>
                    <button type="button" className="btn" disabled={draft.length < 2} title={draft.length < 2 ? '증거 2개를 고르면 나란히 볼 수 있습니다.' : undefined} onClick={() => { draft.forEach((id) => void loadEvidence(id)); setSideBySide(true) }}>나란히 보기</button>
                    <button type="button" className="btn btn--primary" disabled={!draft.length} onClick={closePick}>입력창에 붙이기</button>
                  </footer>
                </>
              )}
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

function Shell({ embedded = false }: { embedded?: boolean }) {
  return (
    <div className={`${styles.page} ${embedded ? styles.embedded : ''}`}>
      {!embedded && <TopNav />}
    </div>
  )
}
