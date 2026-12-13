import type { GameApi } from './client'
import type {
  AccuseResponse,
  AvailableEvidence,
  GameEvent,
  ChatReply,
  CreateSessionResponse,
  EvidenceDetail,
  EndingDetails,
  Message,
  ReconstructionSelections,
  RelationGraph,
  SessionState,
} from './types'
import { endingToResponse } from './types'

// ============================================================
// Backend Response Types
// ============================================================

interface BackendEvent {
  type: string
  characterId?: string
  evidenceId?: string
  acquiredBy?: 'consent'
}

interface BackendGameState {
  sessionId: string
  phase: 'PROLOGUE' | 'INVESTIGATION' | 'ACCUSATION' | 'FINISHED'
  activeCharacterId: string
  unlockedCharacters: string[]
  collection: {
    score: number
    total: number
  }
  canAccuse: boolean
  attemptsLeft: number
  outcome: string | null
  revision: number
  currentChapter?: string
  unlockedChapters?: string[]
  advanceableChapters?: string[]
  chapterBlockers?: Record<string, string[]>
  reconstructionCompleted?: boolean
  inferenceHistory?: {
    status: 'verified'
    meaning: string
    evidenceIds: string[]
    revision: number
  }[]
  e30ConsentAvailable?: boolean
  e30ConsentGranted?: boolean
  events: BackendEvent[]
}

interface BackendEvidenceItem {
  evidenceId: string
  name: string
  score: number
  stage: string
}

interface BackendAvailableEvidence {
  items: AvailableEvidence[]
}

interface BackendEvidenceDetail {
  hasPrivatePhoto?: boolean
  id: string
  title: string
  body: string | null
  holderId: string
  acquiredBy: 'question' | 'present' | 'initial' | 'consent' | null
  confirmedRelations: { id: string; label: string }[]
}

interface BackendEvidenceCollect {
  evidenceId: string
  created: boolean
  game: BackendGameState
}

interface BackendEvidenceList {
  items: BackendEvidenceItem[]
  collectedCount: number
  totalCount: number
}

interface BackendChatHistory {
  sessionId: string
  characterId: string
  messages: {
    userMessage: string
    displayText: string
    presentedEvidenceIds?: string[]
  }[]
}

interface BackendChatReply {
  characterId: string
  display_text: string
  game: BackendGameState
}

interface BackendRelations {
  nodes: {
    id: string
    label: string
  }[]
  edges: {
    id: string
    sourceId: string
    targetId: string
    relation: string
    relationType?: string
    confirmationStatus?: 'VERIFIED_FACT' | 'CHARACTER_CLAIM' | 'PLANNED_EVENT' | 'CO_MENTION' | 'VERIFIED_CONFLICT'
    temporalContext?: string
    incidentYear?: number | null
    evidenceIds?: string[]
    statementCharacterIds?: string[]
    inferenceRefs?: string[]
  }[]
}

interface BackendAccuseResponse {
  verdict?: 'FULL' | 'ESTIMATED'
  result: 'CORRECT' | 'INCORRECT' | 'NOT_ENOUGH_EVIDENCE'
  attemptsLeft: number
  game: BackendGameState
}

// Server ending payload is declared centrally as EndingDetails.

// ============================================================
// Configuration
// ============================================================

const BASE = import.meta.env.VITE_API_BASE_URL ?? '/api'

const TIMEOUT_MS = 15_000

/** 서버가 한 번에 받는 제시 증거 수. /chat에 evidenceIds가 dev 반영되면 2로 올린다(요청 몸체는 이미 준비됨) */
export const SERVER_PRESENT_MAX = 2

const CHAT_TIMEOUT_MS =
  Number(import.meta.env.VITE_CHAT_TIMEOUT_MS) || 90_000

// ============================================================
// HTTP Client
// ============================================================
export class ApiHttpError extends Error {
  constructor(
    message: string,
    public readonly status: number,
  ) {
    super(message)
    this.name = 'ApiHttpError'
  }
}

export async function request<T>(
  path: string,
  init?: RequestInit,
  timeoutMs = TIMEOUT_MS,
  attempt = 0,
): Promise<T> {
  const controller = new AbortController()

  const timer = setTimeout(
    () => controller.abort(),
    timeoutMs,
  )

  let response: Response

  try {
    response = await fetch(`${BASE}${path}`, {
      headers: {
        'Content-Type': 'application/json',
      },
      credentials: 'include',
      ...init,
      signal: controller.signal,
    })
  } catch (error) {
    if (
      error instanceof DOMException &&
      error.name === 'AbortError'
    ) {
      throw new Error(
        '서버 응답 시간이 초과되었습니다. 다시 시도해 주세요.',
      )
    }

    throw new Error(
      '서버에 연결할 수 없습니다. FastAPI 실행 상태를 확인해 주세요.',
    )
  } finally {
    clearTimeout(timer)
  }

  if (!response.ok) {
    // 조회(GET)만 429일 때 최대 2번 잠깐 쉬고 다시 보낸다. 상태를 바꾸는 POST는 revision 충돌이 날 수 있어 자동 재시도하지 않는다
    const method = (init?.method ?? 'GET').toUpperCase()
    if (response.status === 429 && method === 'GET' && attempt < 2) {
      const sec = Number(response.headers.get('Retry-After'))
      const wait = Number.isFinite(sec) && sec > 0 ? Math.min(sec, 3) * 1000 : 800 * (attempt + 1)
      await new Promise((resolve) => setTimeout(resolve, wait))
      return request<T>(path, init, timeoutMs, attempt + 1)
    }
    // 요청 과다(429): 서버 원문 대신 안내 문구로 통일
    if (response.status === 429) {
      const sec = Number(response.headers.get('Retry-After'))
      throw new ApiHttpError(
        Number.isFinite(sec) && sec > 0
          ? `요청이 너무 잦습니다. ${Math.ceil(sec)}초 뒤에 다시 시도해 주세요.`
          : '요청이 너무 잦습니다. 잠시 뒤에 다시 시도해 주세요.',
        429,
      )
    }

    let message = ''

    try {
      const body = (await response.json()) as {
        message?: unknown
        detail?: unknown
      }

      const detail = body.message ?? body.detail

      if (typeof detail === 'string') {
        message = detail
      }
    } catch {
      // JSON이 아닌 오류 응답은 기본 메시지 사용
    }

    throw new ApiHttpError(
      message || `요청에 실패했습니다 (${response.status})`,
      response.status,
    )
  }

  return (await response.json()) as T
}

export function post(body: unknown): RequestInit {
  return {
    method: 'POST',
    body: JSON.stringify(body),
  }
}

function gamePath(sessionId: string): string {
  return `/games/${encodeURIComponent(sessionId)}`
}

/** 서버 증거 사진 주소. 획득한 증거만 서버가 내려주고(아니면 404), 세션 쿠키로 확인한다 */
export function endingImageUrl(
  sessionId: string,
  kind: 'card' | 'scene' | 'images/1' | 'images/2',
): string {
  return `${BASE.replace(/\/+$/, '')}${gamePath(sessionId)}/ending/${kind}`
}

export function storyEventImageUrl(
  sessionId: string,
  eventKey: string,
): string {
  return `${BASE.replace(/\/+$/, '')}${gamePath(sessionId)}/story-events/${encodeURIComponent(eventKey)}/image`
}

export function evidencePhotoUrl(sessionId: string, evidenceId: string, thumbnail = false): string {
  return `${BASE}${gamePath(sessionId)}/evidence/${encodeURIComponent(evidenceId)}/photo${thumbnail ? '?thumbnail=true' : ''}`
}

// ============================================================
// Response Adapters
// ============================================================

function toSessionState(
  game: BackendGameState,
  evidence: BackendEvidenceItem[],
  evidenceTotal?: number,
): SessionState {
  return {
    sessionId: game.sessionId,
    unlockedNpcs: game.unlockedCharacters,
    foundEvidence: evidence.map((item) => item.evidenceId),
    evidenceNames: Object.fromEntries(evidence.map((item) => [item.evidenceId, item.name])),
    collection: game.collection,
    attemptsLeft: game.attemptsLeft,
    canAccuse: game.canAccuse,
    phase: game.phase,
    activeCharacterId: game.activeCharacterId,
    outcome: game.outcome,
    revision: game.revision,
    evidenceTotal,
    currentChapter: game.currentChapter,
    unlockedChapters: game.unlockedChapters ?? [],
    advanceableChapters: Array.isArray(game.advanceableChapters) ? game.advanceableChapters : undefined,
    chapterBlockers: game.chapterBlockers ?? {},
    reconstructionCompleted: game.reconstructionCompleted ?? false,
    inferenceHistory: game.inferenceHistory ?? [],
    consentAvailable: game.e30ConsentAvailable ?? false,
    consentGranted: game.e30ConsentGranted ?? false,
  }
}

function toGameEvents(
  events: BackendEvent[],
): ChatReply['events'] {
  const result: ChatReply['events'] = []

  for (const event of events) {
    if (
      event.type === 'EVIDENCE_COLLECTED' &&
      event.evidenceId
    ) {
      result.push({
        type: 'evidence_found',
        id: event.evidenceId,
        ...(event.acquiredBy === 'consent' ? { acquiredBy: 'consent' as const } : {}),
      })
    }

    if (
      event.type === 'NPC_UNLOCKED' &&
      event.characterId
    ) {
      result.push({
        type: 'npc_unlocked',
        id: event.characterId,
      })
    }
  }

  return result
}

// 같은 브라우저의 다른 탭에서도 동일 세션 대화를 동시에 요청하지 않습니다.
// Web Locks를 사용할 수 없는 환경에서는 서버 revision 검증이 최종 방어선입니다.
async function withSessionChatLock<T>(
  sessionId: string,
  task: () => Promise<T>,
): Promise<T> {
  if (typeof navigator === 'undefined' || !navigator.locks) return task()
  return navigator.locks.request(
    `serin-chat-${sessionId}`,
    { ifAvailable: true },
    (lock) => {
      if (!lock) throw new Error('이전 대화가 처리 중입니다. 완료된 뒤 다시 질문해 주세요.')
      return task()
    },
  )
}

// ============================================================
// NPC Selection
// ============================================================

async function ensureNpcSelected(
  sessionId: string,
  npcId: string,
): Promise<void> {
  const path = gamePath(sessionId)

  let game = await request<BackendGameState>(path)

  // 프롤로그가 완료되지 않은 경우 조사 단계로 전환
  // 오프닝 종료 시 명시적 호출은 별도로 유지
  if (game.phase === 'PROLOGUE') {
    game = await request<BackendGameState>(
      `${path}/prologue/complete`,
      { method: 'POST' },
    )
  }

  if (game.phase !== 'INVESTIGATION') {
    throw new Error('현재 NPC와 대화할 수 없는 단계입니다.')
  }

  if (!game.unlockedCharacters.includes(npcId)) {
    throw new Error('아직 해금되지 않은 인물입니다.')
  }

  if (game.activeCharacterId !== npcId) {
    await request<BackendGameState>(
      `${path}/characters/${encodeURIComponent(npcId)}/select`,
      { method: 'POST' },
    )
  }
}

// ============================================================
// Game API
// ============================================================


export interface DetectiveContext {
  prompt: string
  evidenceCount: number
  testimonyCount: number
  transcriptsExcluded: boolean
}

export function getDetectiveContext(
  sessionId: string,
): Promise<DetectiveContext> {
  return request<DetectiveContext>(
    `${gamePath(sessionId)}/detective/context`,
    { cache: 'no-store' },
  )
}


export interface DetectivePairing {
  pairingCode: string
  expiresIn: number
  mcpUrl: string
}

export function getDetectiveRemoteStatus(
  sessionId: string,
): Promise<{ enabled: boolean }> {
  return request(
    `${gamePath(sessionId)}/detective/remote-status`,
    { cache: 'no-store' },
  )
}

export function createDetectivePairing(
  sessionId: string,
): Promise<DetectivePairing> {
  return request(
    `${gamePath(sessionId)}/detective/pair`,
    post({ consent: true }),
  )
}

export function revokeDetectivePairing(
  sessionId: string,
): Promise<{ revoked: boolean }> {
  return request(
    `${gamePath(sessionId)}/detective/revoke`,
    post({}),
  )
}

export const httpApi: GameApi = {
  // 다음 챕터로 전환. 진행 조건은 서버가 판단한다
  advanceChapter: async (sessionId, expectedRevision, targetChapter): Promise<GameEvent[]> => {
    const game = await request<BackendGameState>(`${gamePath(sessionId)}/chapter/advance`, post({ expectedRevision, targetChapter }))
    return toGameEvents(game.events ?? [])
  },

  getChapterTitles: async (sessionId): Promise<Record<string, string>> => {
    const res = await request<{ chapters?: { code: string; title: string }[] }>(`${gamePath(sessionId)}/content/overview`)
    return Object.fromEntries((res.chapters ?? []).map((c) => [c.code, c.title]))
  },

  // 프롤로그 완료 및 조사 단계 전환
  completePrologue: async (sessionId): Promise<void> => {
    const path = gamePath(sessionId)
    const game = await request<BackendGameState>(path)

    if (game.phase === 'INVESTIGATION') return

    if (game.phase !== 'PROLOGUE') {
      throw new Error('프롤로그를 완료할 수 없는 단계입니다.')
    }

    const result = await request<BackendGameState>(
      `${path}/prologue/complete`,
      { method: 'POST' },
    )

    if (result.phase !== 'INVESTIGATION') {
      throw new Error('조사 단계로 전환하지 못했습니다.')
    }
  },

  // ----------------------------------------------------------
  // 1. 게임 생성
  // ----------------------------------------------------------

  createSession: async (): Promise<CreateSessionResponse> => {
    const game = await request<BackendGameState>(
      '/games',
      { method: 'POST' },
    )

    // 증거함 칸 수(기존판 10, 확장판 30)와 시작 증거를 알기 위해 증거 목록을 함께 받습니다.
    // 실패해도 게임 생성은 그대로 진행하고, 다음 상태 조회 때 다시 채워집니다.
    let evidence: BackendEvidenceList | undefined
    try {
      evidence = await request<BackendEvidenceList>(`${gamePath(game.sessionId)}/evidence`)
    } catch {
      evidence = undefined
    }

    return {
      state: toSessionState(game, evidence?.items ?? [], evidence?.totalCount),
      notes: [],
    }
  },

  // ----------------------------------------------------------
  // 2. 게임 상태 조회
  // ----------------------------------------------------------

  getState: async (
    sessionId: string,
  ): Promise<SessionState> => {
    const path = gamePath(sessionId)

    const [game, evidence] = await Promise.all([
      request<BackendGameState>(path),
      request<BackendEvidenceList>(`${path}/evidence`),
    ])

    return toSessionState(game, evidence.items, evidence.totalCount)
  },

  // ----------------------------------------------------------
  // 3. NPC 대화 기록
  // ----------------------------------------------------------

  getMessages: async (
    sessionId: string,
    npcId: string,
  ): Promise<Message[]> => {
    const path = gamePath(sessionId)

    const game = await request<BackendGameState>(path)

    if (game.phase === 'PROLOGUE') {
      return []
    }

    const history = await request<BackendChatHistory>(
      `${path}/chats/${encodeURIComponent(npcId)}`,
    )

    if (
      history.sessionId !== sessionId ||
      history.characterId !== npcId
    ) {
      throw new Error('대화 기록의 세션이 일치하지 않습니다.')
    }

    const hasPresentations = history.messages.some(
      (item) =>
        Array.isArray(item.presentedEvidenceIds) &&
        item.presentedEvidenceIds.length > 0,
    )

    const evidenceNames = new Map<string, string>()

    if (hasPresentations) {
      try {
        // Only the current player's authorized evidence list.
        const evidence = await request<BackendEvidenceList>(
          `${path}/evidence`,
          { cache: 'no-store' },
        )

        for (const item of evidence.items) {
          if (
            typeof item.evidenceId === 'string' &&
            typeof item.name === 'string' &&
            item.name.trim()
          ) {
            evidenceNames.set(item.evidenceId, item.name)
          }
        }
      } catch {
        // Keep conversation history even if the name lookup fails.
        // Never infer or expose unknown evidence names.
      }
    }

    const restorePlayerMessage = (
      item: BackendChatHistory['messages'][number],
    ): string => {
      const raw = item.presentedEvidenceIds

      if (!Array.isArray(raw)) {
        return item.userMessage
      }

      const ids = [...new Set(
        raw.filter(
          (id): id is string =>
            typeof id === 'string' &&
            /^E(?:0[1-9]|[1-2][0-9]|30)$/.test(id),
        ),
      )].slice(0, 2)

      if (!ids.length) {
        return item.userMessage
      }

      const names = ids.map(
        (id) => evidenceNames.get(id) ?? '제시한 자료',
      )

      return `[증거 제시] ${names.join(' + ')}\n${item.userMessage}`
    }

    // 백엔드가 메시지 시각을 제공하지 않으므로 임시 표시 시각 사용
    const now = Date.now()

    return history.messages.flatMap((item, index): Message[] => {
      const presentedEvidenceIds = Array.isArray(item.presentedEvidenceIds)
        ? [...new Set(
            item.presentedEvidenceIds.filter(
              (id): id is string =>
                typeof id === 'string' &&
                /^E(?:0[1-9]|[1-2][0-9]|30)$/.test(id),
            ),
          )].slice(0, 2)
        : []

      return [
        {
          id: `${npcId}-${index}-player`,
          role: 'player',
          text: restorePlayerMessage(item),
          at: now + index * 2,
          ...(presentedEvidenceIds.length > 0
            ? { presentedEvidenceIds }
            : {}),
        },
        {
          id: `${npcId}-${index}-npc`,
          role: 'npc',
          text: item.displayText,
          at: now + index * 2 + 1,
        },
      ]
    })
  },

  // ----------------------------------------------------------
  // 4. NPC 대화 전송
  // ----------------------------------------------------------

  sendMessage: async (
    sessionId: string,
    npcId: string,
    text: string,
  ): Promise<ChatReply> => withSessionChatLock(sessionId, async () => {
    if (!text.trim()) throw new Error('질문을 입력해 주세요.')
    await ensureNpcSelected(sessionId, npcId)
    const response = await request<BackendChatReply>(
      `${gamePath(sessionId)}/chat`,
      post({ question: text.trim(), presentedEvidenceId: null }),
      CHAT_TIMEOUT_MS,
    )
    return {
      reply: response.display_text,
      events: toGameEvents(response.game.events),
    }
  }),

  // ----------------------------------------------------------
  // 5. NPC에게 증거 제시
  // ----------------------------------------------------------

  presentEvidence: async (
    sessionId: string,
    npcId: string,
    evidenceIds: string[],
    question?: string,
  ): Promise<ChatReply> => withSessionChatLock(sessionId, async () => {
    if (!evidenceIds.length || evidenceIds.length > SERVER_PRESENT_MAX) throw new Error('증거는 한 번에 최대 2개까지 제시할 수 있습니다.')
    await ensureNpcSelected(sessionId, npcId)
    // question은 서버 필수라 비어 있으면 기본 질문. 1개는 기존 presentedEvidenceId, 2개는 evidenceIds(팀장 계약 11/28)
    const ask = question?.trim() || (evidenceIds.length > 1 ? '두 자료에 대해 설명해 주세요.' : '이 증거에 대해 설명해 주세요.')
    const response = await request<BackendChatReply>(
      `${gamePath(sessionId)}/chat`,
      post(
        evidenceIds.length > 1
          ? {
              question: ask,
              evidenceIds,
              allowUnrelatedEvidence: true,
            }
          : {
              question: ask,
              presentedEvidenceId: evidenceIds[0],
            },
      ),
      CHAT_TIMEOUT_MS,
    )
    return {
      reply: response.display_text,
      events: toGameEvents(response.game.events),
    }
  }),

  // ----------------------------------------------------------
  // 6. 증거 상세 조회
  // ----------------------------------------------------------

  getEvidence: async (
    sessionId: string,
    evidenceId: string,
  ): Promise<EvidenceDetail> => {
    // The server permits detailed metadata only for already-collected evidence.
    return request<BackendEvidenceDetail>(
      `${gamePath(sessionId)}/evidence/${encodeURIComponent(evidenceId)}`,
    )
  },

  getAvailableEvidence: async (sessionId): Promise<AvailableEvidence[]> => {
    const response = await request<BackendAvailableEvidence>(
      `${gamePath(sessionId)}/evidence/available`,
    )
    return response.items
  },

  collectEvidence: async (sessionId, evidenceId): Promise<GameEvent[]> => {
    const response = await request<BackendEvidenceCollect>(
      `${gamePath(sessionId)}/evidence/${encodeURIComponent(evidenceId)}/collect`,
      { method: 'POST' },
    )
    return toGameEvents(response.game.events)
  },

  // ----------------------------------------------------------
  // 7. 인물 관계도
  // ----------------------------------------------------------

  getRelations: async (
    sessionId: string,
  ): Promise<RelationGraph> => {
    const response = await request<BackendRelations>(
      `${gamePath(sessionId)}/relationships`,
    )

    return {
      nodes: response.nodes.map((node) => ({
        id: node.id,
        unlocked: true,
      })),

      edges: response.edges.map((edge) => ({
        id: edge.id,
        source: edge.sourceId,
        target: edge.targetId,
        label: edge.relation,
        relationType: edge.relationType,
        confirmationStatus: edge.confirmationStatus,
        temporalContext: edge.temporalContext,
        incidentYear: edge.incidentYear,
        evidenceIds: edge.evidenceIds ?? [],
        statementCharacterIds: edge.statementCharacterIds ?? [],
        inferenceRefs: edge.inferenceRefs ?? [],
      })),
    }
  },

  // ----------------------------------------------------------
  // 8. 범인 지목 / 엔딩
  // ----------------------------------------------------------

  // ISSUE65_ENDING_INTEGRATION_V1
  getEnding: async (sessionId): Promise<EndingDetails> =>
    request<EndingDetails>(`${gamePath(sessionId)}/ending`),

  accuse: async (
    sessionId: string,
    suspectId: string,
    _evidenceIds: string[],
  ): Promise<AccuseResponse> => {
    const path = gamePath(sessionId)

    // 기존 프론트 인터페이스에는 evidenceIds가 있지만,
    // 실제 증거 판정은 백엔드의 저장된 GameState를 사용합니다.
    void _evidenceIds

    const game = await request<BackendGameState>(path)

    const response = await request<BackendAccuseResponse>(
      `${path}/accusations`,
      post({
        suspectId,
        expectedRevision: game.revision,
      }),
    )

    const gameOver = response.game.phase === 'FINISHED'

    const result: AccuseResponse = {
      result:
        response.result === 'CORRECT'
          ? response.verdict ?? 'FULL'
          : response.result === 'INCORRECT'
            ? 'WRONG'
            : 'NOT_ENOUGH_EVIDENCE',

      attemptsLeft: response.attemptsLeft,
      gameOver,
    }

    if (gameOver) {
      try {
        const ending = await request<EndingDetails>(
          `${path}/ending`,
        )

        return endingToResponse(ending, response.attemptsLeft)
      } catch {
        // 지목 결과는 이미 저장되었으므로 재지목하지 않습니다.
        // 엔딩 상세 조회는 별도 요청으로 재시도해야 합니다.
      }
    }

    return result
  },

  // 수사 포기 (확장판 서버 전용). 증거가 부족할 때만 서버가 받아 주고 '증거 부족' 엔딩으로 끝난다.
  giveUp: async (sessionId: string): Promise<AccuseResponse> => {
    const path = gamePath(sessionId)
    const game = await request<BackendGameState>(path)
    await request(`${path}/give-up`, post({ expectedRevision: game.revision }))
    const ending = await request<EndingDetails>(`${path}/ending`)
    return endingToResponse(ending, game.attemptsLeft)
  },

  // 민감 기록 열람 동의. 서버가 조건·권한을 확인하고, 409면 호출한 쪽에서 상태를 다시 읽는다
  giveConsent: async (sessionId: string): Promise<void> => {
    const path = gamePath(sessionId)
    const game = await request<BackendGameState>(path)
    await request(`${path}/consent`, post({ expectedRevision: game.revision, consent: true }))
  },

  // 엔딩 이미지 (게임 종료 후에만). 서버가 확정한 엔딩의 이미지만 순서대로 준다. url은 /api부터 시작하는 경로라 API 서버 주소와 합친다.
  getEndingImages: async (sessionId: string): Promise<string[]> => {
    const res = await request<{ images?: { index: number; url: string }[] }>(`${gamePath(sessionId)}/ending/images`)
    return (res.images ?? [])
      .sort((a, b) => a.index - b.index)
      .map((image) => (/^https?:/.test(BASE) ? new URL(image.url, BASE).href : image.url))
  },

  // 사건 재구성 (확장판 서버 전용). 정답 여부는 서버만 판정하고 accepted로만 알려 준다.
  reconstruct: async (sessionId: string, selections: ReconstructionSelections) => {
    const path = gamePath(sessionId)
    const game = await request<BackendGameState>(path)
    const res = await request<{
      accepted: boolean
      created: boolean
      revision: number
      status?: 'accepted' | 'already_known' | 'needs_review'
      meaning?: string
    }>(
      `${path}/reconstruction`,
      post({ expectedRevision: game.revision, selections }),
    )
    return res
  },

  // 힌트 1단계. 횟수·점수 차감 없고 게임 상태도 바꾸지 않는다. revision이 어긋나면(409) 상태를 다시 읽고 한 번만 재시도한다.
  getHint: async (sessionId: string): Promise<string> => {
    const path = gamePath(sessionId)
    const ask = async () => {
      const game = await request<BackendGameState>(path)
      const result = await request<{
        text: string
        chapter: string
        revision: number
        collectedCount: number
      }>(
        `${path}/agents/hint`,
        post({ expectedRevision: game.revision, level: 1 }),
      )

      if (
        result.revision !== game.revision ||
        (game.currentChapter !== undefined &&
          result.chapter !== game.currentChapter)
      ) {
        throw new Error(
          '수사 상태가 변경되었습니다. 힌트를 다시 확인해 주세요.',
        )
      }

      return result
    }
    try {
      return (await ask()).text
    } catch (error) {
      if (!(error instanceof ApiHttpError && error.status === 409)) throw error
      return (await ask()).text
    }
  },
}


// Detective partner: asynchronous Ollama inference.
export interface DetectiveTurn {
  question: string
  answer: string
  evidenceIds: string[]
  model: string
}

export interface DetectiveJob {
  id: string
  question: string
  status: 'running' | 'succeeded' | 'failed'
  error?: string
}

export interface DetectiveHypothesis {
  id: number
  text: string
  status: 'unverified'
}

export interface DetectiveConversation {
  enabled: boolean
  turns: DetectiveTurn[]
  hypotheses: DetectiveHypothesis[]
  job: DetectiveJob | null
}

export function getDetectiveConversation(sessionId: string) {
  return request<DetectiveConversation>(
    `${gamePath(sessionId)}/detective/conversation`,
    {
      method: 'GET',
      cache: 'no-store',
    },
  )
}

export function startDetectiveJob(
  sessionId: string,
  question: string,
) {
  return request<DetectiveJob>(
    `${gamePath(sessionId)}/detective/jobs`,
    post({ question }),
  )
}

export interface DetectiveGuidance {
  answer: string
  evidenceIds: string[]
  model: 'rules'
  nextLocationId?: string | null
  nextCharacterId?: string | null
  nextActionLabel?: string | null
  nextToolId?: 'evidence' | 'relations' | 'statements' | 'timeline' | 'inference' | 'puzzle' | 'reconstruction' | null
  targetChapter?: string | null
  chapterReady?: boolean | null
  chapterBlockers?: string[]
  revisitChapter?: string | null
}

/** Ollama가 꺼져 있어도 현재 세션의 공개 상태만으로 다음 행동을 안내한다. */
export function getDetectiveGuidance(
  sessionId: string,
  question: string,
): Promise<DetectiveGuidance> {
  return request<DetectiveGuidance>(
    `${gamePath(sessionId)}/detective/guidance`,
    post({ question }),
  )
}
