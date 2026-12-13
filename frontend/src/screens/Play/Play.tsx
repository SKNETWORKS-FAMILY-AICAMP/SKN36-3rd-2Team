import { useEffect, useLayoutEffect, useRef, useState, type ReactNode, type CSSProperties } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  FolderOpen,
  UsersRound,
  MessageSquare,
  Clock3,
  NotebookPen,
  ChevronDown,
  MapPin,
} from 'lucide-react'
import GameHelp from '../../components/GameHelp'
import DetectivePartner from '../../components/DetectivePartner'
import type { DetectiveNavigationTarget } from '../../components/DetectiveOllamaChat'
import FieldTutorial, { isInterviewTutorial, nextInterviewTutorial, previousInterviewTutorial, type FieldTutorialStep } from '../../components/FieldTutorial'
import Toasts from '../../components/Toasts'
import NotesPanel from '../../components/NotesPanel'
import GameSettingsButton from '../../components/GameSettingsButton'
import LoadingStatus from '../../components/LoadingStatus'
import Notebook from '../../components/Notebook'
import { api } from '../../api/client'
import { ApiHttpError, request } from '../../api/httpApi'
import { investigate } from '../../api/investigationApi'
import { getLocations, type LocationAccessResponse } from '../../api/locationApi'
import { getObjectives, objectiveTitle, objectiveDescription, objectiveStatusLabel, type ObjectiveItem } from '../../api/objectiveApi'
import { useGameStore } from '../../store/gameStore'
import { useNoteStore } from '../../store/noteStore'
import { backgroundUrl, fieldPlaces, fieldSubviews, floorMaps, zoomUrl, type Hotspot, type MapRoom, type FieldScene } from '../../data/fieldScenes'
import { NPC_PUBLIC } from '../../data/characters'
import { useChatStore } from '../../store/chatStore'
import Chat from '../Chat/Chat'
import Evidence from '../Evidence/Evidence'
import Relations from '../Relations/Relations'
import Timeline from '../Timeline/Timeline'
import { onPlayOpen } from '../embed'
import ChapterAdvance from '../../components/ChapterAdvance'
import styles from './Play.module.css'

// 목표 창 챕터 이름(타임라인·다음 챕터와 같은 이름). 모르는 값이면 코드 그대로
const CHAPTER_NAME: Record<string, string> = {
  CH00: '프롤로그', CH01: '초기 수사', CH02: '2016년 기록 조사',
  CH03: '2026년 사건 밤 조사', CH04: '최종 추리',
}
const chapterName = (code?: string | null) => (code ? CHAPTER_NAME[code.trim()] ?? code : '')

function Panel({ title, kind, children, onClose }: { title: string; kind: Modal['kind']; children: ReactNode; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const el = ref.current
    if (el && !el.open) el.showModal()
    return () => { if (el?.open) el.close() }
  }, [])
  return (
    <dialog ref={ref} className={`${styles.dialog} ${kind === 'map' ? styles.mapDialog : kind === 'hint' ? styles.hintDialog : kind === 'evidence' || kind === 'relations' ? styles.toolDialog : kind === 'timeline' ? `${styles.toolDialog} ${styles.timelineDialog}` : styles.detailDialog}`} onCancel={(event) => { event.preventDefault(); onClose() }} aria-label={title}>
      <div className={styles.dialogHead}><h2>{title}</h2><button type="button" onClick={onClose}>닫기 ×</button></div>
      {children}
    </dialog>
  )
}

type DockTool = 'evidence' | 'relations' | 'statements' | 'timeline'
const DOCK_LABEL: Record<DockTool, string> = { evidence: '증거', relations: '인물', statements: '진술', timeline: '타임라인' }
const isDockTool = (kind: unknown): kind is DockTool => kind === 'evidence' || kind === 'relations' || kind === 'statements' || kind === 'timeline'

type Modal = { kind: 'evidence' } | { kind: 'relations' } | { kind: 'timeline' } | { kind: 'map' } | { kind: 'hint' } | { kind: 'zoom'; hotspot: Hotspot } | { kind: 'room'; room: MapRoom }

// Issue #243: 서버 게임 상태와 분리된 화면 위치 기록
const PLAY_LOCATION_KEY = 'serin-play-location-v1'

type SavedPlayModal =
  | { kind: 'evidence' | 'relations' | 'timeline' | 'map' | 'hint' }
  | { kind: 'zoom'; hotspotId: string }
  | { kind: 'room'; roomName: string; roomImage: string }

interface SavedPlayLocation {
  sessionId: string
  placeId: string
  subviewId: string | null
  npcId?: string
  modal?: SavedPlayModal | null
  notesOpen?: boolean
  tool?: DockTool
  helpOpen?: boolean
}

// 팝업 전체 데이터 대신 공개 화면 식별자만 저장합니다.
function serializePlayModal(modal: Modal | null): SavedPlayModal | null {
  if (!modal) return null

  if (modal.kind === 'zoom') {
    return { kind: 'zoom', hotspotId: modal.hotspot.id }
  }

  if (modal.kind === 'room') {
    return {
      kind: 'room',
      roomName: modal.room.name,
      roomImage: modal.room.image,
    }
  }

  return { kind: modal.kind }
}

// 현재 화면에 존재하는 팝업만 복원합니다.
function restorePlayModal(
  value: unknown,
  scene: FieldScene,
  inInterview: boolean,
): Modal | null {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    return null
  }

  const saved = value as {
    kind?: unknown
    hotspotId?: unknown
    roomName?: unknown
    roomImage?: unknown
  }

  switch (saved.kind) {
    case 'evidence':
      return { kind: 'evidence' }
    case 'relations':
      return { kind: 'relations' }
    case 'timeline':
      return { kind: 'timeline' }
    case 'map':
      return { kind: 'map' }
    case 'hint':
      return { kind: 'hint' }

    case 'zoom': {
      if (inInterview || typeof saved.hotspotId !== 'string') return null

      const hotspot = scene.hotspots.find(
        (h) => h.id === saved.hotspotId && Boolean(h.zoom),
      )

      return hotspot ? { kind: 'zoom', hotspot } : null
    }

    case 'room': {
      if (
        typeof saved.roomName !== 'string' ||
        typeof saved.roomImage !== 'string'
      ) {
        return null
      }

      const room = floorMaps
        .flatMap((floor) => floor.rooms)
        .find(
          (r) =>
            r.name === saved.roomName &&
            r.image === saved.roomImage,
        )

      return room ? { kind: 'room', room } : null
    }

    default:
      return null
  }
}

function readPlayLocation(sessionId: string): Partial<SavedPlayLocation> | null {
  try {
    const raw: unknown = JSON.parse(localStorage.getItem(PLAY_LOCATION_KEY) ?? 'null')
    if (!raw || typeof raw !== 'object' || Array.isArray(raw)) return null

    const saved = raw as Partial<SavedPlayLocation>
    return saved.sessionId === sessionId ? saved : null
  } catch {
    return null
  }
}

// 목표 창에서 바로 펼쳐 보여 줄 진행 중 목표 수
const GOAL_SHOWN = 3

export default function Play() {
  const navigate = useNavigate()
  const session = useGameStore((s) => s.session)
  const ensureSession = useGameStore((s) => s.ensureSession)
  const starting = useGameStore((s) => s.starting)
  const final = useGameStore((s) => s.final)
  const [detectiveSession, setDetectiveSession] =
    useState<string | null>(null)

  const [restoreError, setRestoreError] = useState('')
  const [restoreRetry, setRestoreRetry] = useState(0)
  const restoreAttempt = useRef<{ retry: number; promise: Promise<void> } | null>(null)
  const setPanel = useNoteStore((s) => s.setPanel)
  const notePanelOpen = useNoteStore((s) => s.panelOpen)
  const notePanelWidth = useNoteStore((s) => s.dockedPanelWidth)

  const [locationSessionId, setLocationSessionId] = useState<string | null>(null)
  const [placeId, setPlaceId] = useState('lobby')
  const [npcId, setNpcId] = useState<string | undefined>(undefined)
  const [subviewId, setSubviewId] = useState<string | null>(null)

  const [modal, setModal] = useState<Modal | null>(null)
  const [dockTool, setDockTool] = useState<DockTool | null>(null)
  const [evidenceFocusId, setEvidenceFocusId] = useState<string | null>(null)
  const [expandedTool, setExpandedTool] = useState(false)
  const [goalOpen, setGoalOpen] = useState(false)
  const [splitRatio, setSplitRatio] = useState(55)
  const workspaceRef = useRef<HTMLDivElement>(null)
  const hintAnchorRef = useRef<HTMLDivElement>(null)
  const dockOpen = dockTool !== null
  const bothPanels = dockOpen && notePanelOpen

  const toggleTool = (kind: DockTool) => {
    // 넓게 보기가 되는 도구(증거·인물) 사이를 오갈 때는 넓게 보기 유지. 닫거나 다른 도구로 가면 작게
    const keepExpanded = dockTool !== kind && (kind === 'evidence' || kind === 'relations')
    if (!keepExpanded) setExpandedTool(false)
    setDockTool((old) => old === kind ? null : kind)
  }
  const closeTool = () => { setExpandedTool(false); setDockTool(null) }
  const openEvidence = (evidenceId?: string) => {
    setEvidenceFocusId(evidenceId ?? null)
    setDockTool('evidence')
  }
  const resizeSplit = (next: number) => {
    const height = workspaceRef.current?.clientHeight ?? 0
    const available = height - 8
    if (available < 400) return
    const min = 200 / available * 100
    setSplitRatio(Math.max(min, Math.min(100 - min, next)))
  }
  useEffect(() => {
    if (modal?.kind !== 'hint') return
    const outside = (e: PointerEvent) => {
      if (e.target instanceof Node && !hintAnchorRef.current?.contains(e.target)) setModal(null)
    }
    const escape = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setModal(null)
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [modal?.kind])
  useEffect(() => {
    if (!expandedTool) return
    const escape = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !document.querySelector('[role="dialog"][aria-modal="true"], dialog[open]')) setExpandedTool(false)
    }
    document.addEventListener('keydown', escape)
    return () => document.removeEventListener('keydown', escape)
  }, [expandedTool])
  const [helpOpen, setHelpOpen] = useState(false)
  const [observationState, setObservationState] = useState<{
    sessionId: string
    items: string[]
  } | null>(null)
  const [hintResult, setHintResult] = useState<{
    key: string
    text: string
  } | null>(null)
  const [hintBusy, setHintBusy] = useState(false)
  const hintLock = useRef(false)
  const [fieldBusy, setFieldBusy] = useState(false)
  const [fieldStatus, setFieldStatus] = useState('')
  const fieldLock = useRef(false)
  const chatTyping = useChatStore((s) => s.typing)
  const chatMessages = useChatStore((s) => s.messages)
  const chatLoaded = useChatStore((s) => s.loaded)
  const chatLoadState = useChatStore((s) => s.loadState)
  const interviewPanelRef = useRef<HTMLDivElement>(null)
  // #351: 승인된 면담 결과는 일반 채팅 기록과 구분해서 표시합니다.
  const [sc0203Result, setSc0203Result] = useState<{
    sessionId: string
    dialogue: string[]
    message: string
    error: boolean
  } | null>(null)

  const sessionId = session?.sessionId

  const observationKey = sessionId
    ? `serin-field-observations-v1:${sessionId}`
    : null

  const observations =
    observationState?.sessionId === sessionId
      ? observationState?.items ?? []
      : []

  useEffect(() => {
    if (!sessionId || !observationKey) return

    let items: string[] = []

    try {
      const raw = JSON.parse(
        localStorage.getItem(observationKey) ?? '[]',
      )

      if (Array.isArray(raw)) {
        items = [...new Set(
          raw.filter(
            (item): item is string =>
              typeof item === 'string' && item.length <= 300,
          ),
        )].slice(0, 200)
      }
    } catch {
      // Ignore malformed local data.
    }

    setObservationState({ sessionId, items })
  }, [sessionId, observationKey])

  useEffect(() => {
    if (
      !observationKey ||
      !observationState ||
      observationState.sessionId !== sessionId
    ) return

    try {
      localStorage.setItem(
        observationKey,
        JSON.stringify(observationState.items),
      )
    } catch {
      // Keep the in-memory record.
    }
  }, [observationKey, observationState, sessionId])
  const phase = session?.phase

  // 새로고침으로 Zustand 상태가 초기화되면 기존 서버 세션을 복원합니다.
  // 저장된 세션이 없는 개발용 화면은 기존처럼 탐색할 수 있습니다.
  useEffect(() => {
    if (sessionId || starting) return
    let savedId: string | null = null
    try { savedId = localStorage.getItem('serin-session-id') } catch { /* 저장소 사용 불가 */ }
    if (!savedId) {
      if (!import.meta.env.DEV) navigate('/', { replace: true })
      return
    }

    // StrictMode 및 starting 변경으로 effect가 다시 실행되어도 같은 요청을 공유합니다.
    if (restoreAttempt.current?.retry !== restoreRetry) {
      setRestoreError('')
      restoreAttempt.current = { retry: restoreRetry, promise: ensureSession() }
    }
    let active = true
    void restoreAttempt.current.promise.then(() => {
      if (!useGameStore.getState().session) throw new Error('게임 세션을 불러오지 못했습니다.')
    }).catch((error: unknown) => {
      if (active) setRestoreError(error instanceof Error ? error.message : '게임 세션을 불러오지 못했습니다.')
    })
    return () => { active = false }
  }, [sessionId, starting, restoreRetry, ensureSession, navigate])

  // 프롤로그나 종료 상태를 조사 단계로 임의 변경하지 않습니다.
  useEffect(() => {
    if (!sessionId || starting) return
    if (final || phase === 'FINISHED') navigate('/final', { replace: true })
    else if (phase === 'PROLOGUE') navigate('/story', { replace: true })
    else if (phase === 'ACCUSATION') navigate('/accuse', { replace: true })
  }, [sessionId, phase, final, starting, navigate])

  const [tutorialStep, setTutorialStep] = useState<FieldTutorialStep | null>(null)

  const hasSeenTutorial = (
    kind: 'field' | 'interview',
    id = sessionId,
  ) => {
    if (!id) return false
    try {
      return localStorage.getItem(`serin-${kind}-guide-v1:${id}`) === 'done'
    } catch {
      return false
    }
  }

  const markTutorialSeen = (kind: 'field' | 'interview') => {
    if (sessionId && phase === 'INVESTIGATION') {
      try {
        localStorage.setItem(`serin-${kind}-guide-v1:${sessionId}`, 'done')
      } catch { /* 현재 화면에서만 종료 */ }
    }
  }

  const finishFieldTutorial = () => {
    if (tutorialStep !== null) {
      markTutorialSeen(isInterviewTutorial(tutorialStep) ? 'interview' : 'field')
    }
    setTutorialStep(null)
  }

  const startInterviewTutorial = () => {
    setTutorialStep('npc')
  }

  const beginInterviewGuide = () => {
    if (inInterview) return

    if (tutorialStep === 'room') {
      markTutorialSeen('field')
    }

    setTutorialStep(
      hasSeenTutorial('interview') ? null : 'npc',
    )
  }

  const advanceTutorial = () => {
    if (tutorialStep === 'inspect') { setTutorialStep('room'); return }
    if (tutorialStep === 'room') { finishFieldTutorial(); return }
    if (!isInterviewTutorial(tutorialStep)) return
    const next = nextInterviewTutorial(tutorialStep)
    if (next) setTutorialStep(next)
    else finishFieldTutorial()
  }

  const previousTutorial = () => {
    if (tutorialStep === 'room') {
      if (!fieldGuidePlace) {
        finishFieldTutorial()
        return
      }
      setPlaceId(fieldGuidePlace)
      setSubviewId(null)
      setTutorialStep('inspect')
      return
    }
    if (!isInterviewTutorial(tutorialStep)) return
    const previous = previousInterviewTutorial(tutorialStep)
    if (previous) setTutorialStep(previous)
  }

  const closePanel = () => {
    if (fieldLock.current) return
    if (modal?.kind === 'zoom' && tutorialStep === 'inspect') setTutorialStep('room')
    setModal(null)
  }

  const revision = session?.revision
  const chapter = session?.currentChapter

  const hintKey = JSON.stringify([
    sessionId,
    chapter,
    revision,
    session?.foundEvidence.length ?? 0,
  ])

  const hint = hintResult?.key === hintKey
    ? hintResult.text
    : ''

  useEffect(() => {
    setHintResult(null)
  }, [hintKey])
  const [objectiveState, setObjectiveState] = useState<{
    sessionId: string
    chapter: string | undefined
    revision: number | undefined
    retry: number
    items: ObjectiveItem[]
    error: boolean
  } | null>(null)
  const [objectiveRetry, setObjectiveRetry] = useState(0)

  useEffect(() => {
    if (!sessionId || phase !== 'INVESTIGATION') return
    let active = true
    setObjectiveState(null)
    void getObjectives(sessionId)
      .then((items) => {
        if (active) setObjectiveState({ sessionId, chapter, revision, retry: objectiveRetry, items, error: false })
      })
      .catch(() => {
        if (active) setObjectiveState({ sessionId, chapter, revision, retry: objectiveRetry, items: [], error: true })
      })
    return () => { active = false }
  }, [sessionId, phase, chapter, revision, objectiveRetry])

  const currentObjectives =
    phase === 'INVESTIGATION' &&
    objectiveState?.sessionId === sessionId &&
    objectiveState?.chapter === chapter &&
    objectiveState?.revision === revision &&
    objectiveState?.retry === objectiveRetry
      ? objectiveState : null

  const objectiveItems = (currentObjectives?.items ?? []).filter(
    (item) => !item.chapter?.trim() || item.chapter.trim() === chapter,
  )

  // 목표 창: 진행 중/완료를 나눠 진행 중은 몇 개만 바로 보여 준다
  const goalActive = objectiveItems.filter((item) => objectiveStatusLabel(item.status) !== '완료')
  const goalDone = objectiveItems.filter((item) => objectiveStatusLabel(item.status) === '완료')
  const renderGoal = (item: ObjectiveItem) => <li key={item.objectiveId} className={styles.objectiveItem}>
                <div className={styles.objectiveHead}>
                  <strong>{objectiveTitle(item)}</strong>
                  <span className={objectiveStatusLabel(item.status) === '완료' ? styles.objectiveDone : styles.objectiveActive}>{objectiveStatusLabel(item.status)}</span>
                </div>
                <p>{objectiveDescription(item)}</p>
              </li>

  const activeGoal = objectiveItems.find(
    (item) => objectiveStatusLabel(item.status) === '진행 중',
  )

  // #269: 실제 게임에서는 서버의 장소 및 조사 권한만 사용합니다.
  const preview = import.meta.env.DEV
  const previewOnly = preview && !sessionId
  const accessEnabled = Boolean(sessionId && phase === 'INVESTIGATION' && !starting && !final)

  const [accessRetry, setAccessRetry] = useState(0)
  const [accessState, setAccessState] = useState<{
    sessionId: string
    chapter: string | undefined
    revision: number | undefined
    retry: number
    data: LocationAccessResponse | null
    error: string
  } | null>(null)

  useEffect(() => {
    if (!accessEnabled || !sessionId) return

    let active = true

    void getLocations(sessionId)
      .then((data) => {
        if (!active) return
        if (data.revision !== revision || data.currentChapter !== chapter) {
          throw new Error('게임 상태가 변경되었습니다. 상태를 다시 확인해 주세요.')
        }
        setAccessState({
          sessionId, chapter, revision, retry: accessRetry, data, error: '',
        })
      })
      .catch((error: unknown) => {
        if (!active) return
        setAccessState((previous) => ({
          sessionId,
          chapter,
          revision,
          retry: accessRetry,
          data: previous && previous.sessionId === sessionId && previous.chapter === chapter
            ? previous.data
            : null,
          error: error instanceof ApiHttpError
            ? `장소 권한을 불러오지 못했습니다. (HTTP ${error.status})`
            : error instanceof Error
              ? error.message
              : '장소 권한을 불러오지 못했습니다.',
        }))
      })

    return () => { active = false }
  }, [accessEnabled, sessionId, chapter, revision, accessRetry])

  const sameAccessSession = Boolean(
    accessEnabled && accessState &&
    accessState.sessionId === sessionId &&
    accessState.chapter === chapter,
  )

  const accessMatches = Boolean(
    sameAccessSession && accessState &&
    accessState.revision === revision &&
    accessState.retry === accessRetry,
  )

  const currentAccess = accessMatches && accessState && !accessState.error
    ? accessState.data
    : null

  const accessError = accessMatches ? accessState?.error ?? '' : ''

  const getInvestigationReason = (
    actionId: string,
  ): string | undefined => {
    for (const location of currentAccess?.locations ?? []) {
      const actions = [
        ...location.actions,
        ...location.subspaces.flatMap(
          (space) => space.actions,
        ),
      ]

      const action = actions.find(
        (item) => item.actionId === actionId,
      )

      if (action) return action.reason ?? undefined
    }

    return undefined
  }

  // 재조회 중에는 화면 위치를 유지하되 이동과 조사 요청은 제한합니다.
  const knownAccess = sameAccessSession ? accessState?.data ?? null : null

  const availablePlaces = previewOnly
    ? fieldPlaces
    : fieldPlaces.filter((p) =>
        knownAccess?.locations.some((item) => item.id === p.id && item.accessible),
      )

  const canEnterPlace = (id: string) =>
    previewOnly || Boolean(
      currentAccess?.locations.some((item) => item.id === id && item.accessible),
    )

  const hasSubviewAccess = (
    data: LocationAccessResponse | null,
    parentId: string,
    subId: string,
  ) => {
    if (previewOnly) return true
    const parent = data?.locations.find((item) => item.id === parentId)
    return Boolean(
      parent?.accessible &&
      parent.subspaces.some((item) => item.id === subId && item.accessible),
    )
  }

  const canEnterSubview = (parentId: string, subId: string) =>
    hasSubviewAccess(currentAccess, parentId, subId)

  // 확보 여부는 서버의 증거함 목록으로 판단합니다.
  // 일반 조사 ID의 증거 키와 기존 별칭만 연결하며 해금 조건은 서버에 맡깁니다.
  const acquiredEvidenceKeys = new Set((session?.foundEvidence ?? []).map((id) => id.toLowerCase()))
  const isActionAcquired = (actionId: string) => {
    const evidenceKey = /^inspect-(e\d+)-[a-z]$/i.exec(actionId)?.[1].toLowerCase()
      ?? (actionId === 'inspect-sensor-record' ? 'e23'
        : actionId === 'inspect-emergency-door-record' ? 'e25'
          : undefined)
    return evidenceKey !== undefined && acquiredEvidenceKeys.has(evidenceKey)
  }

  const hotspotAcquisitionLabel = (hotspot: Hotspot) => {
    const actions = hotspot.subview
      ? (fieldSubviews[hotspot.subview]?.hotspots.flatMap((point) => point.actions ?? []) ?? [])
      : (hotspot.actions ?? [])
    if (actions.length === 0 || !actions.some((action) => isActionAcquired(action.id))) return ''
    return actions.every((action) => isActionAcquired(action.id)) ? ' · 확보함' : ' · 일부 확보함'
  }

  // 현재 서버 응답에 공개된 미확보 조사 동작만 튜토리얼 대상으로 사용합니다.
  const hasAvailableAction = (parentId: string, spaceId: string | null, actionId: string) => {
    if (!currentAccess || phase !== 'INVESTIGATION' || isActionAcquired(actionId)) return false
    const parent = currentAccess.locations.find((item) => item.id === parentId)
    if (!parent?.accessible) return false
    const target = spaceId
      ? parent.subspaces.find((item) => item.id === spaceId)
      : parent
    return Boolean(target?.accessible && target.actions.some(
      (action) => action.actionId === actionId && action.available,
    ))
  }

  const hasAvailableHotspotAction = (parentId: string, spaceId: string | null, hotspot: Hotspot) =>
    Boolean(hotspot.actions?.some((action) => hasAvailableAction(parentId, spaceId, action.id)))

  const leadsToAvailableAction = (parentId: string, hotspot: Hotspot) =>
    Boolean(hotspot.subview && canEnterSubview(parentId, hotspot.subview) &&
      fieldSubviews[hotspot.subview]?.hotspots.some(
        (point) => Boolean(point.zoom) && hasAvailableHotspotAction(parentId, hotspot.subview ?? null, point),
      ))

  const guidePlaces = availablePlaces.filter((p) => canEnterPlace(p.id))
  const fieldGuidePlace = guidePlaces.find((p) => p.hotspots.some(
    (h) => (Boolean(h.zoom) && hasAvailableHotspotAction(p.id, null, h)) ||
      leadsToAvailableAction(p.id, h),
  ))?.id ?? (previewOnly
    ? (canEnterPlace('lobby') ? 'lobby' : guidePlaces.find((p) => p.hotspots.some((h) => Boolean(h.zoom)))?.id)
    : undefined)
  const interviewNpcs = NPC_PUBLIC.filter((npc) => session?.unlockedNpcs.includes(npc.id))
  const canInterview = phase === 'INVESTIGATION' && interviewNpcs.length > 0
  const hasInterviewHistory = (id: string) => (chatMessages[id]?.length ?? 0) > 0
  const hasPresentedEvidence = (id: string) =>
    (chatMessages[id] ?? []).some(
      (message) => (message.presentedEvidenceIds?.length ?? 0) > 0,
    )
  const interviewStatus = (id: string) => {
    const state = chatLoadState[id] ?? (chatLoaded[id] ? 'loaded' : 'idle')
    if (state === 'loading' || state === 'idle') return '기록 확인 중'
    if (state === 'error') return '기록 확인 실패'
    if (hasPresentedEvidence(id)) return '증거 제시 기록 있음'
    return hasInterviewHistory(id) ? '면담 기록 있음' : '아직 확인하지 않음'
  }
  const nextNpc = interviewNpcs.find((npc) => {
    const state = chatLoadState[npc.id] ?? (chatLoaded[npc.id] ? 'loaded' : 'idle')
    return state === 'loaded' && !hasInterviewHistory(npc.id)
  })

  // Issue #243: 서버 세션이 준비된 이후에만 화면 위치를 복원합니다.
  const locationEnabled = Boolean(sessionId && phase === 'INVESTIGATION' && !starting && !final)
  const locationReady = locationEnabled && locationSessionId === sessionId

  const displayPlaceId = sessionId && !locationReady ? 'lobby' : placeId
  const place = availablePlaces.find((p) => p.id === displayPlaceId) ?? availablePlaces[0] ?? fieldPlaces[0]

  const inInterview = locationReady && displayPlaceId === 'interview' && canInterview

  useLayoutEffect(() => {
    if (interviewPanelRef.current) interviewPanelRef.current.inert = fieldBusy
  }, [inInterview, fieldBusy])

  const activeSubviewId =
    (!sessionId || locationReady) &&
    displayPlaceId === place.id &&
    subviewId &&
    place.hotspots.some((h) => h.subview === subviewId) &&
    hasSubviewAccess(knownAccess, place.id, subviewId) &&
    Object.prototype.hasOwnProperty.call(fieldSubviews, subviewId)
      ? subviewId
      : null

  const scene = activeSubviewId ? fieldSubviews[activeSubviewId] : place

  const canShowField = availablePlaces.some((p) => p.id === place.id)

  const canInspect = (hotspot: Hotspot) =>
    !fieldBusy &&
    canEnterPlace(place.id) &&
    (!activeSubviewId || canEnterSubview(place.id, activeSubviewId)) &&
    (!hotspot.subview || canEnterSubview(place.id, hotspot.subview))

  const canInvestigate = (actionId: string) =>
    !inInterview && hasAvailableAction(place.id, activeSubviewId, actionId)

  // #269: 행정·학생회 자료는 장소 이동 없이 탐색합니다.
  const documentSubview =
    activeSubviewId === 'admin' || activeSubviewId === 'student'
      ? scene
      : null

  const visibleScene = documentSubview ? place : scene

  const documentHotspots = visibleScene.hotspots.filter(
    (h) => h.subview === 'admin' || h.subview === 'student',
  )

  const tutorialCandidates = visibleScene.hotspots.filter(canInspect)
  const fieldTutorialTarget = tutorialCandidates.find(
    (h) => Boolean(h.zoom) && hasAvailableHotspotAction(place.id, activeSubviewId, h),
  ) ?? tutorialCandidates.find(
    (h) => leadsToAvailableAction(place.id, h),
  ) ?? (previewOnly ? tutorialCandidates.find((h) => Boolean(h.zoom)) : undefined)
  const fieldTutorialAttr = (hotspot: Hotspot) =>
    fieldTutorialTarget?.id === hotspot.id ? 'field-hotspot' : undefined

  const selectedNpc =
    locationReady && interviewNpcs.some((npc) => npc.id === npcId)
      ? npcId
      : undefined

  // 공개된 서버 목표를 사용하고 증거 해금 규칙을 프론트에 복제하지 않습니다.
  // 면담의 최종 허용 여부는 서버가 검증합니다.
  // These are only UI prerequisites. The approved scene endpoint owns authorization.

  const canCompleteSc0203 = Boolean(
    inInterview && selectedNpc === 'C08' &&
    session?.phase === 'INVESTIGATION' &&
    session.currentChapter === 'CH02' &&
    session.unlockedChapters?.includes('CH02') &&
    session.unlockedNpcs.includes('C08') &&
    !starting && !final,
  )

  const visibleSc0203Result =
    inInterview && selectedNpc === 'C08' && chapter === 'CH02' &&
    sc0203Result?.sessionId === sessionId
      ? sc0203Result : null

  // 현재 서버가 허용하는 실제 화면의 조사 동작만 안내합니다.
  // 목표와 조사 동작의 연결 관계를 추측하거나 해금 조건을 복제하지 않습니다.
  const availableFieldRoutes: { placeId: string; subviewId: string | null; path: string }[] = []
  for (const parent of fieldPlaces) {
    if (!canEnterPlace(parent.id)) continue
    for (const point of parent.hotspots) {
      if (point.zoom) {
        const action = point.actions?.find((item) => hasAvailableAction(parent.id, null, item.id))
        if (action) {
          availableFieldRoutes.push({
            placeId: parent.id, subviewId: null,
            path: [parent.name, point.label, action.label].join(' → '),
          })
        }
      }
      if (!point.subview || !canEnterSubview(parent.id, point.subview)) continue
      const space = fieldSubviews[point.subview]
      if (!space) continue
      for (const child of space.hotspots) {
        if (!child.zoom) continue
        const action = child.actions?.find((item) => hasAvailableAction(parent.id, point.subview ?? null, item.id))
        if (action) {
          availableFieldRoutes.push({
            placeId: parent.id, subviewId: point.subview,
            path: [parent.name, point.label, child.label, action.label].join(' → '),
          })
        }
      }
    }
  }

  const nextFieldRoute =
    (inInterview ? undefined : availableFieldRoutes.find(
      (route) => route.placeId === place.id && route.subviewId === activeSubviewId,
    ) ?? availableFieldRoutes.find((route) => route.placeId === place.id)) ??
    availableFieldRoutes[0]
  const selectedNpcName = interviewNpcs.find((npc) => npc.id === selectedNpc)?.name
  const nextRecommendedText = nextFieldRoute
    ? `현장 조사: ${nextFieldRoute.path}`
    : nextNpc
      ? `${nextNpc.name} 면담 기록을 확인해 보세요.`
      : canInterview
        ? '면담실에서 관련 인물의 후속 질문과 증거 제시를 확인하세요.'
        : '목표와 힌트를 다시 확인해 남은 진행 조건을 살펴보세요.'

  const allObjectivesCompleted =
    objectiveItems.length > 0 &&
    objectiveItems.every(
      (item) => objectiveStatusLabel(item.status) === '완료',
    )

  const goalStatusText =
    !sessionId
      ? '게임을 시작하면 수사 목표를 확인할 수 있습니다.'
      : !currentObjectives
        ? '현재 챕터의 수사 목표를 확인하는 중입니다.'
        : currentObjectives.error
          ? '수사 목표를 불러오지 못했습니다. 목표 다시 확인을 이용해 주세요.'
          : activeGoal
            ? `${objectiveTitle(activeGoal)} · ${objectiveDescription(activeGoal)}`
            : allObjectivesCompleted
              ? '현재 표시된 수사 목표를 모두 완료했습니다.'
              : objectiveItems.length === 0
                ? '현재 챕터에 표시할 수사 목표가 없습니다.'
                : '현재 진행 가능한 목표를 확인해 주세요.'

  const nextActionText =
    !sessionId
      ? '게임을 시작한 후 현장 조사와 면담을 진행할 수 있습니다.'
      : fieldBusy
        ? '조사 또는 상태 갱신이 끝날 때까지 기다려 주세요.'
        : accessError
          ? '상태 다시 확인을 이용해 조사 가능 여부를 확인하세요.'
          : !currentAccess
            ? '장소 및 조사 가능 여부를 확인하는 중입니다.'
            : session?.canAccuse
              ? '최종 추리 또는 남은 수사 목표를 확인하세요.'
              : allObjectivesCompleted
                ? `현재 공개된 목표는 모두 완료했습니다. ${nextRecommendedText}`
                : inInterview && canCompleteSc0203 && !visibleSc0203Result?.dialogue.length
                  ? '학적 변경 경위 면담 버튼으로 공식 면담 기록을 확인할 수 있습니다.'
                  : inInterview && selectedNpcName
                    ? `${selectedNpcName}에게 질문하거나 확보한 증거를 제시하세요.${nextFieldRoute ? ` 현장 조사 가능: ${nextFieldRoute.path}` : ''}`
                    : inInterview
                      ? '면담할 인물을 선택하세요.'
                      : nextFieldRoute
                        ? `현재 조사 가능: ${nextFieldRoute.path}`
                        : canInterview
                          ? '현재 화면에서 추가로 확보할 수 있는 현장 자료가 없습니다. 면담실에서 진술을 확인하거나 목표·힌트를 참고하세요.'
                          : '현재 조사 가능한 지점이 없습니다. 목표·힌트에서 다음 진행 조건을 확인하세요.'

  // 복원 대상은 현재 세션의 유효한 장소, 세부 장소, 면담 인물로 제한합니다.
  useLayoutEffect(() => {
    if (!locationEnabled || !sessionId) {
      if (locationSessionId !== null) {
        setLocationSessionId(null)
        setPlaceId('lobby')
        setSubviewId(null)
        setNpcId(undefined)
        setTutorialStep(null)
      }
      return
    }

    if (locationSessionId === sessionId || !currentAccess) return

    const saved = readPlayLocation(sessionId)
    const savedPlace = availablePlaces.find((p) => p.id === saved?.placeId)
    const savedSubviewId = saved?.subviewId
    const savedNpcId = saved?.npcId

    const nextPlaceId =
      saved?.placeId === 'interview' && canInterview
        ? 'interview'
        : savedPlace?.id ?? availablePlaces[0]?.id ?? 'lobby'

    const nextSubviewId =
      nextPlaceId !== 'interview' &&
      savedPlace &&
      typeof savedSubviewId === 'string' &&
      savedPlace.hotspots.some((h) => h.subview === savedSubviewId) &&
      canEnterSubview(savedPlace.id, savedSubviewId) &&
      Object.prototype.hasOwnProperty.call(fieldSubviews, savedSubviewId)
        ? savedSubviewId
        : null

    const nextNpcId =
      typeof savedNpcId === 'string' &&
      interviewNpcs.some((npc) => npc.id === savedNpcId)
        ? savedNpcId
        : undefined

    const restoredScene = nextSubviewId
      ? fieldSubviews[nextSubviewId]
      : savedPlace ?? availablePlaces[0] ?? fieldPlaces[0]

    const restoredModal = restorePlayModal(
      saved?.modal,
      restoredScene,
      nextPlaceId === 'interview',
    )

    setPlaceId(nextPlaceId)
    setSubviewId(nextSubviewId)
    setNpcId(nextNpcId)
    const safeModal =
      restoredModal?.kind === 'zoom' && !availablePlaces.some((p) => p.id === nextPlaceId)
        ? null
        : restoredModal?.kind === 'room' && restoredModal.room.place &&
            !(restoredModal.room.place === 'interview'
              ? canInterview
              : canEnterPlace(restoredModal.room.place))
          ? null
          : restoredModal

    // 기존 팝업 식별자는 우측 탭으로 복원합니다.
    const restoredTool = isDockTool(saved?.tool) ? saved.tool : safeModal && isDockTool(safeModal.kind) ? safeModal.kind : null
    setDockTool(restoredTool)
    setExpandedTool(false)
    setGoalOpen(false)
    setModal(isDockTool(safeModal?.kind) ? null : safeModal)
    setPanel(saved?.notesOpen === true)
    setHelpOpen(saved?.helpOpen === true && !safeModal)

    const tutorialKind = nextPlaceId === 'interview' ? 'interview' : 'field'
    const seen = hasSeenTutorial(tutorialKind, sessionId)

    setTutorialStep(seen ? null : tutorialKind === 'interview' ? 'npc' : 'inspect')
    setLocationSessionId(sessionId)
  }, [locationEnabled, sessionId, locationSessionId, availablePlaces, canInterview, interviewNpcs, setPanel, currentAccess])

  // 복원이 완료되기 전에 기본 위치로 저장 정보를 덮어쓰지 않습니다.
  useLayoutEffect(() => {
    if (!locationReady || !sessionId || !currentAccess) return

    const zoomId = modal?.kind === 'zoom' ? modal.hotspot.id : null
    const invalidZoom = Boolean(
      zoomId && (inInterview || !canShowField || !scene.hotspots.some((h) => h.id === zoomId && h.zoom)),
    )

    const invalidRoom = modal?.kind === 'room' && modal.room.place &&
      !(modal.room.place === 'interview'
        ? canInterview
        : canEnterPlace(modal.room.place))

    if (invalidZoom || invalidRoom) setModal(null)

    if (!inInterview && !canShowField) return

    const validPlaceId = inInterview ? 'interview' : place.id

    if (placeId !== validPlaceId) setPlaceId(validPlaceId)
    if (subviewId !== activeSubviewId) setSubviewId(activeSubviewId)
    if (npcId !== selectedNpc) setNpcId(selectedNpc)

    const location: SavedPlayLocation = {
      sessionId,
      placeId: validPlaceId,
      subviewId: activeSubviewId,
      npcId: selectedNpc,
      modal: serializePlayModal(invalidZoom || invalidRoom ? null : modal),
      notesOpen: notePanelOpen,
      tool: dockTool ?? undefined,
      helpOpen,
    }

    try {
      localStorage.setItem(PLAY_LOCATION_KEY, JSON.stringify(location))
    } catch { /* 저장소 사용 불가 시 현재 화면 유지 */ }
  }, [locationReady, sessionId, inInterview, place.id, placeId, subviewId, activeSubviewId, npcId, selectedNpc, modal, notePanelOpen, dockTool, helpOpen, currentAccess, canShowField, scene, canInterview])

  // 면담 화면·증거함·관계도의 인물 선택을 Play에서 공통 처리합니다.
  const selectNpc = (id: string) => {
    if (fieldLock.current || !canInterview || !interviewNpcs.some((npc) => npc.id === id)) return
    if (selectedNpc && selectedNpc !== id) useChatStore.getState().clearDraft()
    setNpcId(id)
    setPlaceId('interview')
    setSubviewId(null)
    setModal(null)
    closeTool()
    beginInterviewGuide()
  }

  // 통합 화면의 알림은 주소를 변경하지 않고 Play 내부에서 처리합니다.
  useEffect(() => onPlayOpen((target) => {
    if (phase !== 'INVESTIGATION' || fieldLock.current) return
    if (target.kind === 'evidence') { setExpandedTool(false); setDockTool('evidence') }
    else selectNpc(target.npcId)
  }), [phase, selectNpc])

  const selectPlace = (id: string) => {
    if (fieldLock.current) return
    if (id === 'interview') {
      if (canInterview) {
        setPlaceId('interview')
        setSubviewId(null)
        setModal(null)
        beginInterviewGuide()
      }
      return
    }
    if (!canEnterPlace(id)) return
    setPlaceId(id)
    setSubviewId(null)
    setModal(null)

    if (inInterview) {
      setTutorialStep(hasSeenTutorial('field') ? null : 'inspect')
    }
  }

  const navigateToDetectiveGuide = (target: DetectiveNavigationTarget) => {
    if (fieldLock.current || phase !== 'INVESTIGATION') return

    if (target.characterId) {
      selectNpc(target.characterId)
      return
    }

    if (target.toolId === 'evidence') {
      setExpandedTool(false)
      setDockTool('evidence')
      return
    }

    if (target.locationId) {
      selectPlace(target.locationId)
    }
  }

  const inspect = (hotspot: Hotspot) => {
    if (fieldLock.current || !canInspect(hotspot)) return
    if (hotspot.subview) {
      setSubviewId(hotspot.subview)
      return
    }
    setFieldStatus('')
    if (sessionId) {
      const item = `${scene.name} · ${hotspot.label} 살펴봄`

      setObservationState((previous) => {
        const items = previous?.sessionId === sessionId
          ? previous.items
          : []

        return {
          sessionId,
          items: items.includes(item)
            ? items
            : [...items, item].slice(-200),
        }
      })
    }
    if (hotspot.zoom) setModal({ kind: 'zoom', hotspot })
  }

  // #351: SC-0203는 일반 LLM 대화가 아닌 서버의 승인된 장면 완료 API로 처리합니다.
  const completeSc0203 = async () => {
    const current = useGameStore.getState().session
    if (
      !current || current.sessionId !== sessionId || !canCompleteSc0203 ||
      fieldLock.current || useChatStore.getState().typing !== null
    ) return

    const sid = current.sessionId
    const path = `/games/${encodeURIComponent(sid)}`
    const isCurrent = () => useGameStore.getState().session?.sessionId === sid

    fieldLock.current = true
    setFieldBusy(true)
    setFieldStatus('')
    setSc0203Result({
      sessionId: sid, dialogue: [], message: '면담 기록을 확인하는 중입니다.', error: false,
    })

    let dialogue: string[] = []
    let message = ''
    let failed = false

    const run = async () => {
      if (!isCurrent() || useChatStore.getState().typing !== null) {
        throw new Error('현재 진행 중인 대화를 먼저 완료해 주세요.')
      }

      // 화면의 선택만으로 서버 NPC가 선택됐다고 가정하지 않습니다.
      const latest = await api.getState(sid)
      if (!isCurrent()) return
      if (
        latest.sessionId !== sid || latest.phase !== 'INVESTIGATION' ||
        latest.currentChapter !== 'CH02' || !latest.unlockedChapters?.includes('CH02') ||
        !latest.unlockedNpcs.includes('C08') ||
        typeof latest.revision !== 'number' || !Number.isInteger(latest.revision) ||
        latest.revision < 0
      ) {
        throw new Error('현재 면담할 수 없습니다. 수사 상태를 다시 확인해 주세요.')
      }


      // NPC 선택 API는 같은 NPC를 재선택하면 revision을 변경하지 않습니다.
      // 다른 NPC가 선택된 상태라면 서버 응답의 새 revision을 사용합니다.
      const selected = await request<{
        sessionId: string
        activeCharacterId: string
        phase: string
        currentChapter?: string
        revision: number
      }>(`${path}/characters/C08/select`, { method: 'POST' })

      if (!isCurrent()) return
      if (
        selected.sessionId !== sid || selected.activeCharacterId !== 'C08' ||
        selected.phase !== 'INVESTIGATION' || selected.currentChapter !== 'CH02' ||
        !Number.isInteger(selected.revision) || selected.revision < latest.revision
      ) {
        throw new Error('서버의 면담 대상 또는 게임 상태를 확인할 수 없습니다.')
      }

      const result = await request<{
        sceneId: string
        created: boolean
        characterId: string
        presentedEvidenceId: string
        dialogue: string[]
        revision: number
      }>(`${path}/scene-completions/sc-0203`, {
        method: 'POST',
        body: JSON.stringify({ expectedRevision: selected.revision }),
      })

      if (!isCurrent()) return
      if (
        !result || result.sceneId !== 'SC-0203' || result.characterId !== 'C08' ||
        typeof result.presentedEvidenceId !== 'string' ||
        !latest.foundEvidence.includes(result.presentedEvidenceId) ||
        typeof result.created !== 'boolean' ||
        !Array.isArray(result.dialogue) || result.dialogue.length !== 3 ||
        !result.dialogue.every((line) => typeof line === 'string' && line.trim().length > 0) ||
        !Number.isInteger(result.revision) ||
        result.revision !== selected.revision + (result.created ? 1 : 0)
      ) {
        throw new Error('면담 결과 형식을 확인할 수 없습니다. 수사 상태를 다시 확인해 주세요.')
      }

      dialogue = result.dialogue
      message = result.created ? '면담을 완료했습니다.' : '이미 완료한 면담 기록입니다.'
    }

    try {
      // 기존 일반 대화와 같은 세션 잠금을 사용합니다. 지원하지 않는 환경은 서버 revision으로 검증합니다.
      if (typeof navigator !== 'undefined' && navigator.locks) {
        await navigator.locks.request(`serin-chat-${sid}`, { ifAvailable: true }, async (lock) => {
          if (!lock) throw new Error('다른 면담이 진행 중입니다. 완료된 후 다시 확인해 주세요.')
          await run()
        })
      } else {
        await run()
      }
    } catch (error) {
      failed = true
      if (error instanceof ApiHttpError) {
        message = error.status === 409
          ? '수사 상태가 변경되었습니다. 상태를 확인한 후 다시 면담해 주세요.'
          : error.status === 403 && error.message === 'Missing evidence'
            ? '아직 이 면담을 할 단계가 아닙니다. 이번 챕터의 다른 인물과 장소를 먼저 조사해 단서를 모은 뒤 다시 시도해 주세요.'
          : error.status === 403
            ? '현재 면담 조건을 충족하지 못했습니다. 수사 목표를 확인해 주세요.'
            : error.status === 404 || error.status === 503
              ? '현재 이 면담 기록을 이용할 수 없습니다.'
              : '면담을 완료하지 못했습니다. 수사 상태를 확인해 주세요.'
      } else {
        message = error instanceof Error ? error.message : '면담 결과를 확인하지 못했습니다.'
      }
      // 요청 결과가 불확실해도 변경 API를 자동 재전송하지 않습니다.
    } finally {
      if (isCurrent()) {
        try {
          await useGameStore.getState().refresh()
        } catch {
          failed = true
          message = `${message} 수사 상태 갱신에 실패했습니다. 상태 다시 확인을 이용해 주세요.`.trim()
        }
        if (isCurrent()) {
          setSc0203Result({ sessionId: sid, dialogue, message, error: failed })
          // 이미 완료된 장면은 revision이 그대로일 수 있으므로 명시적으로 다시 조회합니다.
          setObjectiveRetry((n) => n + 1)
          setAccessRetry((n) => n + 1)
        }
      }
      fieldLock.current = false
      setFieldBusy(false)
    }
  }

  const runInvestigation = async (actionId: string) => {
    const current = useGameStore.getState().session
    if (!current || current.phase !== 'INVESTIGATION' || fieldLock.current) return

    if (
      !currentAccess ||
      current.sessionId !== sessionId ||
      current.revision !== currentAccess.revision ||
      current.currentChapter !== currentAccess.currentChapter ||
      !canInvestigate(actionId)
    ) {
      setFieldStatus('현재 조사할 수 없는 자료입니다. 상태와 수사 목표를 확인해 주세요.')
      return
    }

    fieldLock.current = true
    setFieldBusy(true)
    setFieldStatus('조사 결과를 확인하는 중입니다.')
    try {
      const fresh = await getLocations(current.sessionId)
      const latest = useGameStore.getState().session
      if (!latest || latest.sessionId !== current.sessionId) return
      if (fresh.currentChapter !== latest.currentChapter || fresh.revision !== latest.revision) {
        await useGameStore.getState().refresh()
        setFieldStatus('수사 상태가 변경되었습니다. 상태 갱신 후 다시 조사해 주세요.')
        return
      }
      const permitted = fresh.locations.some(location =>
        location.accessible && (location.actions.some(action => action.actionId === actionId && action.available) ||
          location.subspaces.some(space => space.accessible && space.actions.some(action => action.actionId === actionId && action.available))))
      if (!permitted) {
        setFieldStatus('현재 조사 조건을 충족하지 못했습니다. 수사 목표와 면담 기록을 확인해 주세요.')
        return
      }
      const result = await investigate(current.sessionId, actionId, fresh.revision)
      if (useGameStore.getState().session?.sessionId !== current.sessionId) return
      try {
        await useGameStore.getState().handleEvents(result.created
          ? [{ type: 'evidence_found', id: result.evidenceId }]
          : [])
        setFieldStatus(result.created ? '새 증거를 확보했습니다. 증거함에서 확인하세요.' : '이미 확보한 조사 자료입니다.')
      } catch {
        setFieldStatus('조사 결과는 저장되었지만 화면에 반영하지 못했습니다. 상태를 다시 확인해 주세요.')
      }
    } catch (error) {
      if (error instanceof ApiHttpError) {
        if (error.status === 409) {
          if (useGameStore.getState().session?.sessionId === current.sessionId) {
            await useGameStore.getState().refresh().catch(() => undefined)
          }
          setFieldStatus('게임 상태가 변경되었거나 현재 조사할 수 없습니다. 상태를 확인해 주세요.')
        } else if (error.status === 403) {
          if (useGameStore.getState().session?.sessionId === current.sessionId) {
            await useGameStore.getState().refresh().catch(() => undefined)
          }
          setFieldStatus('현재 조사 조건을 충족하지 않았습니다. 수사 상태와 선행 조건을 확인해 주세요.')
        } else if (error.status === 404) {
          setFieldStatus('현재 이 조사 자료를 찾을 수 없습니다. 상태를 다시 확인해 주세요.')
        } else if (error.status === 503) {
          setFieldStatus('현재 조사 자료를 이용할 수 없습니다. 잠시 후 상태를 다시 확인해 주세요.')
        } else {
          setFieldStatus('조사를 완료하지 못했습니다. 상태를 다시 확인해 주세요.')
        }
      } else {
        setFieldStatus('조사 결과를 확인하지 못했습니다. 상태를 먼저 확인해 주세요.')
      }
    } finally {
      setObjectiveRetry((n) => n + 1)
      setAccessRetry((n) => n + 1)
      fieldLock.current = false
      setFieldBusy(false)
    }
  }

  const syncFieldState = async () => {
    if (fieldLock.current || !useGameStore.getState().session) return
    fieldLock.current = true
    setFieldBusy(true)
    try {
      await useGameStore.getState().refresh()
      setFieldStatus('수사 진행 상태를 갱신했습니다.')
    } catch {
      setFieldStatus('수사 진행 상태를 갱신하지 못했습니다.')
    } finally {
      setAccessRetry((n) => n + 1)
      fieldLock.current = false
      setFieldBusy(false)
    }
  }

  const selectRoom = (room: MapRoom) => {
    if (fieldLock.current) return
    if (room.place) {
      if (room.place === 'interview' ? canInterview : canEnterPlace(room.place)) {
        selectPlace(room.place)
      }
      return
    }
    setModal({ kind: 'room', room })
  }

  const requestHint = async () => {
    const current = useGameStore.getState().session

    if (
      !current ||
      current.phase !== 'INVESTIGATION' ||
      hintLock.current
    ) return

    const requestKey = JSON.stringify([
      current.sessionId,
      current.currentChapter,
      current.revision,
      current.foundEvidence.length,
    ])

    const isCurrent = () => {
      const latest = useGameStore.getState().session

      return latest && requestKey === JSON.stringify([
        latest.sessionId,
        latest.currentChapter,
        latest.revision,
        latest.foundEvidence.length,
      ])
    }

    hintLock.current = true
    setHintBusy(true)
    setHintResult(null)

    try {
      const text = await api.getHint(current.sessionId)

      if (isCurrent()) {
        setHintResult({ key: requestKey, text })
      }
    } catch {
      if (isCurrent()) {
        setHintResult({
          key: requestKey,
          text: '힌트를 불러오지 못했습니다. 다시 확인해 주세요.',
        })
      }
    } finally {
      hintLock.current = false
      setHintBusy(false)
    }
  }

  // 서버 세션과 화면 위치가 준비되기 전에는 조사 화면을 표시하지 않습니다.
  // 세션이 없는 개발용 화면 탐색은 기존처럼 허용합니다.
  let hasSavedSession = false
  try {
    hasSavedSession = Boolean(localStorage.getItem('serin-session-id'))
  } catch { /* 저장소 사용 불가 */ }

  const needsRestore =
    starting ||
    (!sessionId && (hasSavedSession || !preview || Boolean(restoreError))) ||
    (Boolean(sessionId) && !locationReady)

  if (needsRestore) {
    return (
      <div className={styles.page}>
        <header className={styles.header}>
          <div>
            <small>CASE 001 · SERIN ARCHIVE</small>
            <h1>마지막 기록: 졸업하지 못한 밤</h1>
          </div>
        </header>
        <main className={styles.main}>
          {accessEnabled && accessError ? (
            <div className={styles.notice} role="alert">
              <p>{accessError}</p>
              <button type="button" disabled={fieldBusy} onClick={() => void syncFieldState()}>
                상태 다시 확인
              </button>
              <button type="button" onClick={() => navigate('/')}>메인으로 돌아가기</button>
            </div>
          ) : !sessionId && restoreError && !starting ? (
            <div className={styles.notice} role="alert">
              <p>게임 세션 복원 실패: {restoreError}</p>
              <button
                type="button"
                onClick={() => {
                  setRestoreError('')
                  setRestoreRetry((n) => n + 1)
                }}
              >
                다시 시도
              </button>
              <button type="button" onClick={() => navigate('/')}>
                메인으로 돌아가기
              </button>
            </div>
          ) : (
            <LoadingStatus message="수사 화면을 불러오는 중입니다." />
          )}
        </main>
      </div>
    )
  }

  return (
    <div className={styles.page}>
      <header className={styles.header}>
        <div><small>CASE 001 · SERIN ARCHIVE</small><h1>마지막 기록: 졸업하지 못한 밤</h1></div>
        <span>{session?.currentChapter ?? ''}</span>
        <div className={styles.actions}>
          <button type="button" data-tutorial="field-goal" aria-expanded={goalOpen} aria-controls={goalOpen ? 'play-goals' : undefined} onClick={() => setGoalOpen((old) => !old)}>목표</button>
          <div className={styles.hintAnchor} ref={hintAnchorRef}>
            <button type="button" data-tutorial="interview-hint" aria-expanded={modal?.kind === 'hint'} aria-controls={modal?.kind === 'hint' ? 'play-hint' : undefined} onClick={() => setModal((old) => old?.kind === 'hint' ? null : { kind: 'hint' })}>힌트</button>
            {modal?.kind === 'hint' && <section id="play-hint" className={styles.hintPopover} aria-label="힌트">
              <div className={styles.dockHead}><strong>힌트</strong><button type="button" onClick={closePanel} aria-label="힌트 닫기">닫기 ×</button></div>
              <p data-tutorial="interview-hint-text" role="status">{hint || '수사 진행이 어렵다면 힌트를 확인하세요.'}</p>
              <button type="button" disabled={!session || session.phase !== 'INVESTIGATION' || hintBusy} onClick={() => void requestHint()}>{hintBusy ? '불러오는 중…' : '힌트 확인'}</button>
            </section>}
          </div>
          {sessionId && phase === 'INVESTIGATION' && !final && (
            inInterview ? (
              <button
                type="button"
                aria-expanded={detectiveSession === sessionId}
                onClick={() => setDetectiveSession(
                  current => current === sessionId ? null : sessionId
                )}
              >
                {detectiveSession === sessionId
                  ? '동료 형사 닫기'
                  : '동료 형사'}
              </button>
            ) : (
              <DetectivePartner
                key={sessionId}
                sessionId={sessionId}
                onNavigate={navigateToDetectiveGuide}
              />
            )
          )}
          <ChapterAdvance />
          <details className={styles.actionMenu}>
            <summary>
              메뉴
              <ChevronDown size={14} aria-hidden="true" />
            </summary>
            <div
              className={styles.menuPanel}
              onClick={(event) => {
                const target = event.target
                if (
                  target instanceof Element &&
                  event.currentTarget.contains(target) &&
                  target.closest('button')
                ) {
                  event.currentTarget
                    .closest('details')
                    ?.removeAttribute('open')
                }
              }}
            >
          <button type="button" data-tutorial="field-map" onClick={() => setModal({ kind: 'map' })}>설계도</button>
              <GameSettingsButton />
          <button type="button" onClick={() => setHelpOpen(true)}>도움말</button>
          <button
            type="button"
            disabled={fieldBusy || (!inInterview && !fieldGuidePlace)}
            onClick={() => {
              setModal(null)
              if (inInterview) {
                startInterviewTutorial()
              } else if (fieldGuidePlace) {
                setPlaceId(fieldGuidePlace)
                setSubviewId(null)
                setTutorialStep('inspect')
              }
            }}
          >
            {inInterview ? '면담 튜토리얼' : '현장 튜토리얼'}
          </button>
            </div>
          </details>
          {(session?.canAccuse || session?.phase === 'INVESTIGATION') && <button type="button" onClick={() => navigate('/accuse')}>{session?.canAccuse ? '최종 추리' : '수사 포기'}</button>}
        </div>
      </header>
      {tutorialStep && (inInterview || (canShowField && canEnterPlace(place.id))) && !modal && !documentSubview && !helpOpen && !expandedTool && (!notePanelOpen || inInterview) && (isInterviewTutorial(tutorialStep) === inInterview) && <FieldTutorial key={tutorialStep === 'inspect' ? `inspect:${fieldTutorialTarget?.id ?? 'none'}` : tutorialStep} step={tutorialStep} onSkip={finishFieldTutorial} onNext={advanceTutorial} onPrevious={previousTutorial} /> }
      <div className={`${styles.layout} ${styles.workspaceLayout} ${dockOpen || notePanelOpen ? styles.workspaceOpen : ''} ${bothPanels ? styles.bothPanels : ''}`} style={{ '--play-note-width': `${notePanelWidth}px`, '--play-split-top': `${splitRatio}fr`, '--play-split-bottom': `${100 - splitRatio}fr` } as CSSProperties}>
        <aside className={styles.sidebar} data-tutorial="field-place-list">
          <h3 className={styles.sidebarHeading}>
            <MapPin size={15} aria-hidden="true" />
            조사 장소
          </h3>
          {['1층', '2층', '1층 ↔ 2층'].map((floor) => (
            <details
              key={floor}
              className={styles.floorGroup}
              open={floor === '1층' || (!inInterview && place.floor === floor)}
            >
              <summary>
                <span>{floor === '1층 ↔ 2층' ? '층간 이동' : floor}</span>
                <ChevronDown size={14} aria-hidden="true" />
              </summary>
              <div className={styles.floorItems}>
                {fieldPlaces.filter((p) => p.floor === floor).map((p) => (
            <button key={p.id} type="button" disabled={fieldBusy || !canEnterPlace(p.id)} className={!inInterview && canShowField && place.id === p.id ? styles.active : ''} onClick={() => selectPlace(p.id)} aria-pressed={!inInterview && canShowField && place.id === p.id}>
              {p.name}
              <small>
                {p.floor}
                {!previewOnly && (
                  fieldBusy ? ' · 처리 중'
                    : accessError ? ' · 확인 실패'
                    : !currentAccess ? ' · 확인 중'
                    : !canEnterPlace(p.id) ? ' · 이동 제한'
                    : ''
                )}
              </small>
            </button>
                ))}
              </div>
            </details>
          ))}
          <h3 className={styles.sidebarHeading}>면담</h3>
          <button type="button" data-tutorial="field-interview" disabled={!canInterview} className={inInterview ? styles.active : ''} aria-pressed={inInterview} onClick={() => selectPlace('interview')}>면담실<small>2층</small></button>
          {inInterview && <section data-tutorial="interview-npc-list" className={styles.interviewList}>
            <h3>면담 대상</h3>
            {interviewNpcs.map((npc) => <button key={npc.id} type="button" disabled={fieldBusy} className={selectedNpc === npc.id ? styles.active : ''} aria-pressed={selectedNpc === npc.id} onClick={() => selectNpc(npc.id)}>{npc.name}<small>{npc.title} · {interviewStatus(npc.id)}</small></button>)}
          </section>}
        </aside>
        <main className={styles.main}>
          <div className={styles.toastAnchor}><Toasts /></div>
          {previewOnly && <p className={styles.preview}>개발용 화면 탐색 · 실제 증거 획득은 게임 세션에서만 가능합니다.</p>}
          {accessEnabled && !currentAccess && (
            <div className={styles.notice} role="status">
              {accessError || '장소 및 조사 권한을 확인하는 중입니다.'}
              {accessError && <button type="button" disabled={fieldBusy} onClick={() => void syncFieldState()}>상태 다시 확인</button>}
            </div>
          )}
          {starting && !sessionId && <p className={styles.notice} role="status">게임 세션을 불러오는 중입니다.</p>}
          {!sessionId && restoreError && <div className={styles.notice} role="alert">
            <p>게임 세션 복원 실패: {restoreError}</p>
            <button type="button" disabled={starting} onClick={() => { setRestoreError(''); setRestoreRetry((n) => n + 1) }}>다시 시도</button>
            <button type="button" onClick={() => navigate('/')}>메인으로 돌아가기</button>
          </div>}
          {goalOpen && <section id="play-goals" className={`${styles.notice} ${styles.goalNotice}`} aria-label="현재 목표">
            <strong>현재 목표{chapter ? ` · ${chapterName(chapter)}` : ''}</strong>

          {!sessionId ? <p>게임을 시작하면 현재 수사 목표를 확인할 수 있습니다.</p>
            : !currentObjectives ? <p role="status">목표를 불러오는 중입니다.</p>
            : currentObjectives.error ? <p role="alert">{goalStatusText}</p>
            : objectiveItems.length === 0 ? <p>{goalStatusText}</p>
            : <>
              {/* 진행 중 목표는 앞의 3개만 펼치고, 나머지와 완료한 목표는 접어 둔다(면담 화면이 가려지지 않게) */}
              {goalActive.length > 0
                ? <ul className={styles.objectiveList}>{goalActive.slice(0, GOAL_SHOWN).map(renderGoal)}</ul>
                : <p>{goalStatusText}</p>}
              {goalActive.length > GOAL_SHOWN && <details className={styles.goalDetail}><summary>진행 중인 목표 {goalActive.length - GOAL_SHOWN}개 더 보기</summary>
                <ul className={styles.objectiveList}>{goalActive.slice(GOAL_SHOWN).map(renderGoal)}</ul>
              </details>}
              {goalDone.length > 0 && <details className={styles.goalDetail}><summary>완료한 목표 {goalDone.length}개</summary>
                <ul className={styles.objectiveList}>{goalDone.map(renderGoal)}</ul>
              </details>}
            </>}
          {sessionId && !session.canAccuse && allObjectivesCompleted && (
            <section className={styles.progressGuide} aria-label="다음 진행 추천">
              <strong>다음 진행 추천</strong>
              <p>{nextRecommendedText}</p>
              <div className={styles.progressGuideActions}>
                {nextFieldRoute && <button type="button" disabled={fieldBusy} onClick={() => selectPlace(nextFieldRoute.placeId)}>현장 조사로 이동</button>}
                {nextNpc && <button type="button" disabled={fieldBusy || !canInterview} onClick={() => selectNpc(nextNpc.id)}>{nextNpc.name} 면담 열기</button>}
              </div>
            </section>
          )}
          {sessionId && <button type="button" disabled={fieldBusy} onClick={() => setObjectiveRetry((n) => n + 1)}>목표 다시 확인</button>}
           <details className={styles.goalDetail}><summary>다음 행동 · 수사관의 혼잣말</summary><p>{nextActionText}</p></details>
          </section>}
          {inInterview ? <>
            <div className={styles.titlebar}>
              <h2>면담실 <small>2층</small></h2>
              {canCompleteSc0203 && (
                <button
                  type="button"
                  disabled={fieldBusy || chatTyping !== null}
                  onClick={() => void completeSc0203()}
                >
                  {fieldBusy ? '면담 확인 중…' : visibleSc0203Result?.dialogue.length ? '면담 기록 다시 확인' : '학적 변경 경위 공식 면담 (진행 필수)'}
                </button>
              )}
            </div>
            {visibleSc0203Result && (
              <section className={styles.notice} aria-label="서미란 면담 기록">
                {visibleSc0203Result.dialogue.length > 0 && (
                  <details open>
                    <summary>서미란 면담 기록</summary>
                    {visibleSc0203Result.dialogue.map((line, index) => (
                      <p key={index}>{line}</p>
                    ))}
                  </details>
                )}
                {visibleSc0203Result.message && (
                  <p role={visibleSc0203Result.error ? 'alert' : 'status'}>{visibleSc0203Result.message}</p>
                )}
                {visibleSc0203Result.error && (
                  <button
                    type="button"
                    disabled={fieldBusy || chatTyping !== null}
                    onClick={() => {
                      const sid = sessionId
                      void syncFieldState().then(() => {
                        if (useGameStore.getState().session?.sessionId !== sid) return
                        setObjectiveRetry((n) => n + 1)
                      })
                    }}
                  >상태 다시 확인</button>
                )}
                {visibleSc0203Result.error && fieldStatus && <p role="status">{fieldStatus}</p>}
              </section>
            )}
            <div ref={interviewPanelRef} className={`${styles.embeddedPanel} ${styles.interviewPanel}`} aria-busy={fieldBusy}>
              <Chat
                embedded
                npcId={selectedNpc}
                onNpcSelect={selectNpc}
                officialInterview={canCompleteSc0203 ? {
                  onComplete: completeSc0203,
                  busy: fieldBusy,
                  completed: Boolean(visibleSc0203Result?.dialogue.length),
                } : undefined}
                partnerPanel={
                  sessionId &&
                  phase === 'INVESTIGATION' &&
                  detectiveSession === sessionId &&
                  !final ? (
                    <DetectivePartner
                      key={sessionId}
                      sessionId={sessionId}
                      inline
                      onClose={() => setDetectiveSession(null)}
                      onNavigate={navigateToDetectiveGuide}
                    />
                  ) : undefined
                }
              />
            </div>
          </> : !canShowField ? (
            <p className={styles.notice} role="status">
              {accessError ? '조사 장소를 확인하지 못했습니다.' : !currentAccess ? '조사 장소를 확인하는 중입니다.' : '현재 이동 가능한 조사 장소가 없습니다. 수사 목표와 게임 진행 상태를 확인해 주세요.'}
            </p>
          ) : <>
          <div className={styles.titlebar}>
            <h2>{visibleScene.name} <small>{visibleScene.floor}</small></h2>
            {activeSubviewId && !documentSubview && <button type="button" onClick={() => setSubviewId(null)}>← {place.name}으로 돌아가기</button>}
          </div>
          <div className={styles.scene} data-tutorial="field-scene">
            <img className={styles.background} src={backgroundUrl(visibleScene.image)} alt={`${visibleScene.name} 배경`} draggable={false} />
            {visibleScene.hotspots.filter((h) => h.placement !== 'navigation' && h.subview !== 'admin' && h.subview !== 'student').map((h) => (
              <button key={h.id} type="button" className={`${styles.hotspot} ${hotspotAcquisitionLabel(h) === ' · 확보함' ? styles.acquiredHotspot : hotspotAcquisitionLabel(h) ? styles.partialHotspot : ''} ${h.labelSide === 'before' ? `${styles.hotspotLeft} ${styles.hotspotBefore}` : h.labelSide === 'above' ? styles.hotspotAbove : h.labelSide === 'left' ? styles.hotspotLeft : h.labelSide === 'right' ? styles.hotspotRight : styles.hotspotCenter}`} style={{ left: `${h.x}%`, top: `${h.y}%`, maxWidth: h.labelSide === 'left' ? `calc(${h.x}% + var(--hotspot-anchor-offset) - 4px)` : h.labelSide === 'before' ? `calc(${h.x}% - 4px)` : h.labelSide === 'right' ? `calc(${100 - h.x}% + var(--hotspot-anchor-offset) - 4px)` : `calc(${Math.min(h.x, 100 - h.x) * 2}% - 6px)` }}
                data-tutorial={fieldTutorialAttr(h)} onClick={() => inspect(h)} disabled={!canInspect(h)} aria-label={`${h.label}${hotspotAcquisitionLabel(h)}`}>
                <span className={styles.dot} aria-hidden="true" /> <span className={styles.hotLabel}>{h.label}{hotspotAcquisitionLabel(h)}</span>
              </button>
            ))}
          </div>
          {visibleScene.id === 'counsel' &&
            session?.currentChapter === 'CH02' && (
              <section
                className={styles.notice}
                aria-label="상담실 조사 안내"
              >
                <strong>상담 기록 조사</strong>

                {!objectiveItems.some(
                  (item) => item.objectiveId === 'OBJ_TALK_SEOMIRAN',
                ) ? (
                  <p>
                    현재 공개된 수사 목표와 관련 자료를
                    먼저 확인하세요.
                  </p>
                ) : (
                  <>
                    <p>
                      당시 상담 경위는 관련 인물의 면담을
                      통해 확인할 수 있습니다.
                    </p>

                    {interviewNpcs.some(
                      (npc) => npc.id === 'C05',
                    ) && (
                      <button
                        type="button"
                        disabled={fieldBusy || !canInterview}
                        onClick={() => selectNpc('C05')}
                      >
                        정유라 면담하기
                      </button>
                    )}
                  </>
                )}
              </section>
            )}

          {visibleScene.hotspots.some((h) => h.placement === 'navigation') && (
            <div className={styles.sceneNavigation} role="group" aria-label="관련 장소 이동">
              <span className={styles.navigationLabel}>관련 장소</span>
              {visibleScene.hotspots.filter((h) => h.placement === 'navigation').map((h) => (
                <button key={h.id} type="button" className={styles.navigationButton} data-tutorial={fieldTutorialAttr(h)} aria-label={h.label} disabled={!canInspect(h)} onClick={() => inspect(h)}>
                  {h.label} <span aria-hidden="true">→</span>
                </button>
              ))}
            </div>
          )}
          {documentHotspots.length > 0 && (
            <div className={styles.sceneNavigation} role="group" aria-label="자료 탐색">
              <span className={styles.navigationLabel}>자료 탐색</span>
              {documentHotspots.map((h) => (
                <button
                  key={h.id}
                  type="button"
                  className={`${styles.navigationButton} ${hotspotAcquisitionLabel(h) === ' · 확보함' ? styles.acquiredHotspot : hotspotAcquisitionLabel(h) ? styles.partialHotspot : ''}`}
                  aria-haspopup="dialog"
                  data-tutorial={fieldTutorialAttr(h)}
                  aria-label={`${h.label}${hotspotAcquisitionLabel(h)}`}
                  disabled={!canInspect(h)}
                  onClick={() => inspect(h)}
                >
                  {h.subview === 'admin'
                    ? '행정 자료 살펴보기'
                    : '학생회 자료 살펴보기'}{hotspotAcquisitionLabel(h)}
                </button>
              ))}
            </div>
          )}

          <details className={styles.records}>
            <summary>현장 기록 · {observations.length}건</summary>
            {observations.length === 0 ? <p>아직 살펴본 조사 지점이 없습니다.</p> : <ul>{observations.map((item) => <li key={item}>{item}</li>)}</ul>}
          </details>
          </>}
        </main>
        {(dockOpen || notePanelOpen) && <div ref={workspaceRef} className={`${styles.rightWorkspace} ${bothPanels ? styles.splitWorkspace : ''}`}>
          {dockTool && <section id="play-tool-panel" aria-label={DOCK_LABEL[dockTool]} className={`${styles.dockSection} ${expandedTool ? styles.expandedTool : ''}`}>
            <div className={styles.dockHead}>
              <strong>{DOCK_LABEL[dockTool]}</strong>
              <div>
                {(dockTool === 'evidence' || dockTool === 'relations') && <button type="button" aria-expanded={expandedTool} onClick={() => setExpandedTool((old) => !old)}>{expandedTool ? '접기' : '넓게 보기'}</button>}
                <button type="button" aria-label={`${DOCK_LABEL[dockTool]} 닫기`} onClick={closeTool}>×</button>
              </div>
            </div>
            <div className={`${styles.embeddedPanel} ${styles.dockBody} ${dockTool === 'evidence' || dockTool === 'relations' ? styles.wideContent : ''}`} data-tutorial={dockTool === 'statements' ? 'interview-statements-panel' : undefined}>
              {dockTool === 'evidence' && <Evidence embedded initialEvidenceId={evidenceFocusId} onNpcSelect={selectNpc} onTimelineSelect={() => setDockTool('timeline')} onClose={() => { closeTool(); if (canInterview) selectPlace('interview') }} />}
              {dockTool === 'relations' && <Relations embedded onNpcSelect={selectNpc} onEvidenceSelect={openEvidence} />}
              {dockTool === 'statements' && <Notebook compact mode="statements" />}
              {dockTool === 'timeline' && <Timeline embedded />}
            </div>
          </section>}
          {bothPanels && <div className={styles.splitGrip} role="separator" aria-label="진술 등 위쪽 패널과 노트 높이 조절" aria-orientation="horizontal" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(splitRatio)} aria-valuetext={`위 ${Math.round(splitRatio)}%, 아래 ${Math.round(100 - splitRatio)}%`} tabIndex={0}
            onPointerDown={(event) => { event.preventDefault(); event.currentTarget.setPointerCapture(event.pointerId) }}
            onPointerMove={(event) => {
              if (!event.currentTarget.hasPointerCapture(event.pointerId)) return
              const rect = workspaceRef.current?.getBoundingClientRect()
              if (rect && rect.height > 8) resizeSplit((event.clientY - rect.top - 4) / (rect.height - 8) * 100)
            }}
            onDoubleClick={() => resizeSplit(55)}
            onKeyDown={(event) => {
              if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
                event.preventDefault(); resizeSplit(splitRatio + (event.key === 'ArrowUp' ? -5 : 5))
              }
            }}
          />}
          {notePanelOpen && <div id="play-notes-panel" className={styles.dockedNotes} data-tutorial="interview-notes-panel"><NotesPanel docked /></div>}
        </div>}
        <nav className={styles.tools} aria-label="수사 도구">
          <h3>수사 도구</h3>
          <button type="button" data-tutorial="field-evidence" aria-expanded={dockTool === 'evidence'} aria-controls={dockTool === 'evidence' ? 'play-tool-panel' : undefined} disabled={phase !== 'INVESTIGATION'} onClick={() => toggleTool('evidence')}><FolderOpen size={19} aria-hidden="true" /><span>증거</span><small>{session?.foundEvidence.length ?? 0}개</small></button>
          <button type="button" aria-expanded={dockTool === 'relations'} aria-controls={dockTool === 'relations' ? 'play-tool-panel' : undefined} disabled={phase !== 'INVESTIGATION'} onClick={() => toggleTool('relations')}><UsersRound size={19} aria-hidden="true" /><span>인물</span></button>
          <button type="button" data-tutorial="interview-statements" aria-expanded={dockTool === 'statements'} aria-controls={dockTool === 'statements' ? 'play-tool-panel' : undefined} onClick={() => toggleTool('statements')}><MessageSquare size={19} aria-hidden="true" /><span>진술</span></button>
          <button type="button" aria-expanded={dockTool === 'timeline'} aria-controls={dockTool === 'timeline' ? 'play-tool-panel' : undefined} disabled={phase !== 'INVESTIGATION'} onClick={() => toggleTool('timeline')}><Clock3 size={19} aria-hidden="true" /><span>타임라인</span></button>
          <button type="button" data-tutorial="interview-notes" aria-expanded={notePanelOpen} aria-controls={notePanelOpen ? "play-notes-panel" : undefined} onClick={() => setPanel(!notePanelOpen)}><NotebookPen size={19} aria-hidden="true" /><span>노트</span></button>
          {/* 사건 기록 보관함 자리(StoryEventOverlay가 「기록」 버튼으로 채운다) */}
          <span id="story-archive-slot" style={{ display: 'contents' }} />
        </nav>
      </div>
      <GameHelp open={helpOpen} onClose={() => setHelpOpen(false)} />
      {documentSubview && !modal && !helpOpen && (
        <Panel
          key="document-exploration"
          kind="zoom"
          title={`${place.name} · ${documentSubview.id === 'admin' ? '행정 자료' : '학생회 자료'}`}
          onClose={() => {
            if (!fieldLock.current) setSubviewId(null)
          }}
        >
          <img
            className={styles.detailImage}
            src={backgroundUrl(documentSubview.image)}
            alt="자료 보관 영역"
            draggable={false}
          />
          <p>보관된 자료를 살펴보세요.</p>
          {documentSubview.hotspots.filter((h) => Boolean(h.zoom)).map((h) => (
            <button
              key={h.id}
              type="button"
              disabled={!canInspect(h)}
              onClick={() => inspect(h)}
            >
              {h.label} 살펴보기{hotspotAcquisitionLabel(h)}
            </button>
          ))}
        </Panel>
      )}
      {modal && !isDockTool(modal.kind) && modal.kind !== 'hint' && <Panel kind={modal.kind} title={modal.kind === 'map' ? '설계도 · 구 본관' : modal.kind === 'zoom' ? modal.hotspot.label : modal.kind === 'room' ? modal.room.name : ''} onClose={closePanel}>
        {modal.kind === 'map' && <>
          <div className={styles.plans}>
            {floorMaps.map((floor) => <section key={floor.name} className={styles.plan}><h3>{floor.name}</h3>
              {floor.rooms.map((room, i) => <button key={`${room.name}-${i}`} type="button" className={`${styles.room} ${room.place ? styles.roomPlace : ''} ${room.rect[2] <= 21 ? styles.roomCompact : ''}`}
                style={{ left: `${room.rect[0]}%`, top: `${room.rect[1]}%`, width: `${room.rect[2]}%`, height: `${room.rect[3]}%` }} disabled={fieldBusy || Boolean(room.place && (room.place === 'interview' ? !canInterview : !canEnterPlace(room.place)))} onClick={() => selectRoom(room)}>
                <img src={backgroundUrl(room.image)} alt="" loading="lazy" /><span>{room.name}</span>
              </button>)}
            </section>)}
          </div>
          <p className={styles.preview}>건물 구조 안내입니다. 현재 게임 상태에 따라 이동 가능한 장소가 달라집니다.</p>
        </>}
        {modal.kind === 'room' && <><img className={styles.detailImage} src={backgroundUrl(modal.room.image)} alt={modal.room.name} /><p>{modal.room.description ?? '건물 구조를 확인할 수 있는 공간입니다.'}</p><button type="button" onClick={() => setModal({ kind: 'map' })}>← 설계도로 돌아가기</button></>}
        {modal.kind === 'zoom' && modal.hotspot.zoom && <><img className={styles.detailImage} src={zoomUrl(modal.hotspot.zoom)} alt={`${modal.hotspot.label} 확대`} />{modal.hotspot.actions?.length ? <>
          <p>{modal.hotspot.actions.every((action) => isActionAcquired(action.id))
            ? '이 조사 지점의 증거를 모두 확보했습니다. 증거함에서 다시 확인할 수 있습니다.'
            : '조사 버튼을 눌러 자료를 확인하세요. 확보한 증거는 증거함에서 볼 수 있습니다.'}</p>
          {modal.hotspot.actions.map((action) => (
            <div key={action.id}>
              <button
                type="button"
                disabled={fieldBusy || !canInvestigate(action.id)}
                onClick={() => void runInvestigation(action.id)}
              >
                {action.label}{isActionAcquired(action.id) ? ' · 확보함' : ''}
              </button>

              {!isActionAcquired(action.id) &&
                !canInvestigate(action.id) &&
                currentAccess && (
                  <p role="status">
                    {getInvestigationReason(action.id) ??
                      '관련 수사 목표를 먼저 확인하세요.'}
                  </p>
                )}
            </div>
          ))}
          {session?.phase === 'INVESTIGATION' &&
            modal.hotspot.actions.some((action) => !isActionAcquired(action.id) && !canInvestigate(action.id)) && (
              <p role="status">{accessError ? '조사 가능 여부를 확인하지 못했습니다. 상태를 다시 확인해 주세요.' : !currentAccess ? '조사 가능 여부를 확인하는 중입니다.' : '각 자료에 표시된 조사 조건을 확인하세요.'}</p>
            )}
          {session?.phase !== 'INVESTIGATION' && <p>오프닝을 완료한 실제 게임 세션에서 조사할 수 있습니다.</p>}
          {fieldStatus && <p role="status">{fieldStatus}</p>}
          {session && <button type="button" disabled={fieldBusy} onClick={() => void syncFieldState()}>상태 다시 확인</button>}
        </> : <p>현장 관찰용 자료입니다.</p>}</>}
      </Panel>}
    </div>
  )
}
