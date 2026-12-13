// CH02 이후 진행 API: 면담 중 자료 확인, 추론 제출. 획득·판정은 서버만 한다.
import { ApiHttpError, post, request } from './httpApi'
import { investigate, type InvestigationResult } from './investigationApi'

const gamePath = (sessionId: string) => `/games/${encodeURIComponent(sessionId)}`

// 인물 선택(POST)은 한 번에 하나씩만 보낸다(빠르게 인물을 바꿔도 동시에 몰리지 않게). 실패해도 다음 요청은 진행
let selectChain: Promise<unknown> = Promise.resolve()
function selectNpc<T>(sessionId: string, npcId: string): Promise<T> {
  const run = selectChain.catch(() => undefined).then(() =>
    request<T>(`${gamePath(sessionId)}/characters/${encodeURIComponent(npcId)}/select`, { method: 'POST' }))
  selectChain = run
  return run
}

/** 면담 중 자료 확인. 서버가 「지금 revision에 선택된 인물」을 보므로 그 인물을 다시 선택한 뒤 받은 revision으로 조사한다 */
export async function investigateWithNpc(sessionId: string, npcId: string, actionId: string): Promise<InvestigationResult> {
  const game = await selectNpc<{ revision: number }>(sessionId, npcId)
  return investigate(sessionId, actionId, game.revision)
}

export interface InferenceResult {
  accepted: boolean
  created: boolean
  revision: number
  status?: 'accepted' | 'already_known' | 'no_new' | 'needs_more_investigation' | 'chapter_ready' | 'follow_up_required'
  meaning?: string | null
  chapterReady?: boolean | null
  chapterBlockers?: string[]
}

/** 추론 제출(증거 2~3개). 오답도 200 + accepted:false */
export const submitInference = (sessionId: string, expectedRevision: number, evidenceIds: string[]) =>
  request<InferenceResult>(`${gamePath(sessionId)}/inferences`, post({ expectedRevision, evidenceIds }))
/** 레거시 증거(E01~E10): 서버에 기록된 실제 제시 이력만으로 받을 수 있는 증거를 조회한다. */
export async function listLegacyEvidence(sessionId: string, npcId: string, _draft: string[] = []) {
  await selectNpc(sessionId, npcId)
  return request<{ revision: number; items: { evidenceId: string }[] }>(`${gamePath(sessionId)}/legacy-evidence`)
}

/** 레거시 증거 받기. 서버가 저장한 제시 이력과 revision을 다시 검증한다. */
export const inspectLegacyEvidence = (sessionId: string, evidenceId: string, expectedRevision: number, presentedEvidenceIds: string[] = []) =>
  request<InvestigationResult>(`${gamePath(sessionId)}/legacy-evidence/${encodeURIComponent(evidenceId)}/inspect`, post({ expectedRevision, presentedEvidenceIds }))

/** 조사·추론 오류를 플레이어 문장으로. 403에도 어떤 증거가 필요한지는 말하지 않는다 */
export function progressErrorText(error: unknown): string {
  const status = error instanceof ApiHttpError ? error.status : 0
  if (status === 403) {
    // Only explicitly approved player-facing guidance is exposed.
    if (error instanceof ApiHttpError && (
      error.message === '확보한 상담 연락 기록을 정유라에게 제시하고 당시 상담 경위에 관한 진술을 먼저 확인하세요.' ||
      error.message === '먼저 이 인물에게 해당 자료와 관련된 질문을 하여 진술을 확인하세요.'
    )) {
      return error.message
    }
    return '아직 확인할 수 없습니다. 다른 단서를 먼저 찾아 보세요.'
  }
  if (status === 409) return '게임 상태가 바뀌었습니다. 다시 시도해 주세요.'
  if (status === 429) return '요청이 잠시 몰렸습니다. 잠시 후 다시 시도해 주세요.'
  if (status === 503) return '지금은 자료를 불러올 수 없습니다. 잠시 후 다시 시도해 주세요.'
  return error instanceof Error ? error.message : '요청에 실패했습니다.'
}
