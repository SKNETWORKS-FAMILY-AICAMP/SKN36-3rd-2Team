// CH02 이후 진행 API: 면담 중 자료 확인, 추론 제출. 획득·판정은 서버만 한다.
import { ApiHttpError, post, request } from './httpApi'
import { investigate, type InvestigationResult } from './investigationApi'

const gamePath = (sessionId: string) => `/games/${encodeURIComponent(sessionId)}`

/** 면담 중 자료 확인. 서버가 「지금 revision에 선택된 인물」을 보므로 그 인물을 다시 선택한 뒤 받은 revision으로 조사한다 */
export async function investigateWithNpc(sessionId: string, npcId: string, actionId: string): Promise<InvestigationResult> {
  const game = await request<{ revision: number }>(`${gamePath(sessionId)}/characters/${encodeURIComponent(npcId)}/select`, { method: 'POST' })
  return investigate(sessionId, actionId, game.revision)
}

export interface InferenceResult {
  accepted: boolean
  created: boolean
  revision: number
}

/** 추론 제출(증거 2~3개). 오답도 200 + accepted:false */
export const submitInference = (sessionId: string, expectedRevision: number, evidenceIds: string[]) =>
  request<InferenceResult>(`${gamePath(sessionId)}/inferences`, post({ expectedRevision, evidenceIds }))

/** 조사·추론 오류를 플레이어 문장으로. 403에도 어떤 증거가 필요한지는 말하지 않는다 */
export function progressErrorText(error: unknown): string {
  const status = error instanceof ApiHttpError ? error.status : 0
  if (status === 403) return '아직 확인할 수 없습니다. 다른 단서를 먼저 찾아 보세요.'
  if (status === 409) return '게임 상태가 바뀌었습니다. 다시 시도해 주세요.'
  if (status === 503) return '지금은 자료를 불러올 수 없습니다. 잠시 후 다시 시도해 주세요.'
  return error instanceof Error ? error.message : '요청에 실패했습니다.'
}