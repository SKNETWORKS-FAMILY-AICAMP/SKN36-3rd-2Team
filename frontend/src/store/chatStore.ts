
import { create } from 'zustand'
import { api } from '../api/client'
import { ApiHttpError } from '../api/httpApi'
import type { Message } from '../api/types'
import { useGameStore } from './gameStore'

interface ChatStore {
  messages: Record<string, Message[]>
  loaded: Record<string, boolean>
  /** 서버 대화 기록 조회 상태. 실패를 빈 대화 기록과 구분한다. */
  loadState: Record<string, 'idle' | 'loading' | 'loaded' | 'error'>
  typing: string | null
  error: string | null
  canRetry: boolean
  /** 입력창 위에 붙인 제시할 증거(최대 2개). 면담 화면·증거 화면이 함께 쓴다 */
  draft: string[]

  clear: () => void
  /** 증거를 칩으로 붙인다. 이미 있거나 2개가 차 있으면 false */
  addDraft: (evidenceId: string) => boolean
  removeDraft: (evidenceId: string) => void
  clearDraft: () => void
  load: (npcId: string) => Promise<void>
  send: (npcId: string, text: string) => Promise<void>
  present: (
    npcId: string,
    evidenceIds: string[],
    title: string,
    /** 증거와 함께 보낼 질문. 없으면 기본 질문 */
    question?: string,
  ) => Promise<void>
  retry: () => Promise<void>
}

/** 동시 제시 상한(문서 결정) */
export const MAX_DRAFT = 2

let tmp = 0
let inFlight = false
let messageEpoch = 0
let sessionEpoch = 0
let activeRunEpoch = 0

const local = (
  role: Message['role'],
  text: string,
): Message => ({
  id: `t${tmp++}`,
  role,
  text,
  at: Date.now(),
})

type Pending = {
  npcId: string
  playerText: string
  call: (sid: string) => ReturnType<typeof api.sendMessage>
  presentedEvidenceIds?: string[]
}

let last: Pending | null = null

/** 실패 뒤 서버 기록이 화면보다 늦게 저장될 때 다시 불러오는 시점(ms) */
const LATE_SYNC_DELAYS = [4_000, 10_000]

export const useChatStore = create<ChatStore>((set, get) => {
  /**
   * 응답 실패 직후 서버 기록에 이번 질문이 아직 없으면 화면을 덮어쓰지 않고,
   * 잠시 뒤 서버 기록을 다시 불러와 늦게 저장된 질문·답을 채운다.
   */
  const scheduleLateSync = (npcId: string, sid: string, session: number) => {
    for (const delay of LATE_SYNC_DELAYS) {
      window.setTimeout(async () => {
        const same = () =>
          session === sessionEpoch &&
          useGameStore.getState().session?.sessionId === sid
        if (!same() || get().typing === npcId) return
        try {
          const history = await api.getMessages(sid, npcId)
          if (!same() || get().typing === npcId) return
          const shown = get().messages[npcId] ?? []
          if (history.length < shown.length) return
          ++messageEpoch
          set({
            messages: { ...get().messages, [npcId]: history },
            error: null,
          })
          await useGameStore.getState().refresh().catch(() => undefined)
        } catch {
          // 다음 시점에 다시 시도한다.
        }
      }, delay)
    }
  }

  const run = async (
    npcId: string,
    playerText: string,
    call: Pending['call'],
    presentedEvidenceIds: string[] = [],
    isRetry = false,
  ) => {
    const sid = useGameStore.getState().session?.sessionId

    if (!sid || inFlight || get().typing) return

    inFlight = true

    const currentRun = ++activeRunEpoch
    const currentSession = sessionEpoch

    ++messageEpoch

    // 이전 게임의 비동기 응답은 현재 게임에 반영하지 않습니다.
    const isCurrent = () =>
      currentSession === sessionEpoch &&
      currentRun === activeRunEpoch &&
      useGameStore.getState().session?.sessionId === sid

    last = { npcId, playerText, call, presentedEvidenceIds }

    const current = get().messages[npcId] ?? []
    const outgoing = isRetry ? current : [
      ...current,
      {
        ...local('player', playerText),
        ...(presentedEvidenceIds.length > 0
          ? { presentedEvidenceIds }
          : {}),
      },
    ]

    set({
      messages: {
        ...get().messages,
        [npcId]: outgoing,
      },
      typing: npcId,
      error: null,
      canRetry: false,
    })

    try {
      const reply = await call(sid)

      if (!isCurrent()) return

      const saved = get().messages[npcId] ?? []

      ++messageEpoch

      set({
        messages: {
          ...get().messages,
          [npcId]: [
            ...saved,
            local('npc', reply.reply),
          ],
        },
        loadState: {
          ...get().loadState,
          [npcId]: 'loaded',
        },
        loaded: {
          ...get().loaded,
          [npcId]: true,
        },
        canRetry: false,
      })

      last = null

      // 답변은 서버에 저장됐으므로 자동 재전송하지 않습니다.
      try {
        await useGameStore.getState().handleEvents(reply.events)
      } catch {
        if (isCurrent()) {
          set({
            error:
              '답변은 저장됐지만 진행 상태 갱신에 실패했습니다. 새로고침하여 확인해 주세요.',
          })
        }
      }
    } catch (error) {
      if (!isCurrent()) return

      const isConflict =
        error instanceof ApiHttpError && error.status === 409

      const isHttp = true
      let recovered = false

      if (isHttp) {
        // 요청이 이미 처리됐을 가능성이 있으므로 서버 기록을 조회합니다.
        try {
          const history = await api.getMessages(sid, npcId)

          if (!isCurrent()) return

          // 서버가 아직 이번 질문을 저장하지 않았으면 화면에 보낸 질문을 남긴다
          const shown = get().messages[npcId] ?? []
          const caughtUp = history.length >= shown.length

          ++messageEpoch

          set({
            messages: {
              ...get().messages,
              [npcId]: caughtUp ? history : shown,
            },
            loaded: {
              ...get().loaded,
              [npcId]: true,
            },
            loadState: {
              ...get().loadState,
              [npcId]: 'loaded',
            },
          })

          recovered = caughtUp
          if (!caughtUp) scheduleLateSync(npcId, sid, currentSession)
        } catch {
          // 네트워크 단절 시 기존 화면 상태를 유지합니다.
        }

        if (!isCurrent()) return

        try {
          await useGameStore.getState().refresh()
        } catch {
          // 마지막으로 확인된 세션 상태를 유지합니다.
        }
      }

      if (!isCurrent()) return

      // 403·422는 서버가 처리하지 않고 거절한 것이라 「처리됐을 수 있음」 안내를 붙이지 않는다
      const rejected = error instanceof ApiHttpError && (error.status === 403 || error.status === 422)

      const message =
        error instanceof Error
          ? error.message
          : '대화에 실패했습니다.'

      set({
        error: isConflict
          ? '다른 요청으로 게임 상태가 변경됐습니다. 기록을 새로 불러왔습니다. 질문을 확인한 뒤 다시 입력해 주세요.'
          : isHttp && !rejected
            ? `${message} 요청이 서버에서 처리됐을 수 있으므로 자동 재전송하지 않습니다. 대화 기록을 확인해 주세요.`
            : message,
        canRetry: !isHttp,
      })

      if (isHttp && recovered) {
        last = null
      }
    } finally {
      // 이전 요청이 새 게임의 전송 상태를 변경하지 못하도록 합니다.
      if (currentRun === activeRunEpoch) {
        inFlight = false

        if (currentSession === sessionEpoch) {
          set({ typing: null })
        }
      }
    }
  }

  return {
    messages: {},
    loaded: {},
    loadState: {},
    typing: null,
    error: null,
    canRetry: false,
    draft: [],

    addDraft(id) {
      const { draft } = get()
      if (draft.includes(id) || draft.length >= MAX_DRAFT) return false
      set({ draft: [...draft, id], error: null })
      return true
    },
    removeDraft(id) {
      set({ draft: get().draft.filter((x) => x !== id), error: null })
    },
    clearDraft() {
      set({ draft: [], error: null })
    },

    // 새 게임 시작 시 이전 게임의 모든 채팅 상태를 초기화합니다.
    clear() {
      ++messageEpoch
      ++sessionEpoch
      ++activeRunEpoch

      inFlight = false
      last = null
      tmp = 0

      set({
        messages: {},
        loaded: {},
        loadState: {},
        typing: null,
        error: null,
        canRetry: false,
        draft: [],
      })
    },

    retry: async () => {
      if (last) {
        await run(
          last.npcId,
          last.playerText,
          last.call,
          last.presentedEvidenceIds,
          true,
        )
      }
    },

    async load(npcId) {
      const sid = useGameStore.getState().session?.sessionId
      if (!sid) return

      if (get().loadState[npcId] === 'loading') return

      set({
        loadState: {
          ...get().loadState,
          [npcId]: 'loading',
        },
        loaded: {
          ...get().loaded,
          [npcId]: false,
        },
      })

      const epoch = messageEpoch
      const currentSession = sessionEpoch

      const isCurrent = () =>
        epoch === messageEpoch &&
        currentSession === sessionEpoch &&
        useGameStore.getState().session?.sessionId === sid

      try {
        const history = await api.getMessages(sid, npcId)

        // 이전 게임의 GET 응답이 새 게임의 대화를 덮지 않도록 합니다.
        if (isCurrent() && !inFlight) {
          set({
            messages: {
              ...get().messages,
              [npcId]: history,
            },
            loadState: {
              ...get().loadState,
              [npcId]: 'loaded',
            },
            loaded: {
              ...get().loaded,
              [npcId]: true,
            },
          })
        }
      } catch {
        // 기록 조회 실패만으로 새 대화를 차단하지 않되,
        // 빈 기록과 구분할 수 있도록 실패 상태를 보존합니다.
        if (isCurrent()) {
          set({
            loadState: {
              ...get().loadState,
              [npcId]: 'error',
            },
            loaded: {
              ...get().loaded,
              [npcId]: false,
            },
          })
        }
      } finally {
        // 성공 시에만 loaded=true가 된다. 실패를 미면담으로 표시하지 않는다.
      }
    },

    send: (npcId, text) =>
      run(
        npcId,
        text,
        (sid) => api.sendMessage(sid, npcId, text),
      ),

    present: (npcId, evidenceIds, title, question) =>
      run(
        npcId,
        question ? `[증거 제시] ${title}\n${question}` : `[증거 제시] ${title}`,
        (sid) => api.presentEvidence(sid, npcId, evidenceIds, question),
        evidenceIds,
      ),
  }
})
