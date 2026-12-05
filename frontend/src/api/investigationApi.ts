// 현장 조사 전용 API. 획득 조건과 점수는 서버에서만 판정합니다.
import { request } from './httpApi'

export interface InvestigationResult {
  evidenceId: string
  created: boolean
  score: number
  total: number
  revision: number
}

export async function investigate(
  sessionId: string,
  actionId: string,
  expectedRevision: number,
): Promise<InvestigationResult> {
  if (!Number.isInteger(expectedRevision) || expectedRevision < 0) {
    throw new Error('서버의 게임 상태를 확인할 수 없습니다.')
  }

  const path = `/games/${encodeURIComponent(sessionId)}`

  const result = await request<InvestigationResult>(
    `${path}/investigations/${encodeURIComponent(actionId)}`,
    {
      method: 'POST',
      body: JSON.stringify({ expectedRevision }),
    },
  )

  if (
    !result ||
    typeof result.evidenceId !== 'string' ||
    typeof result.created !== 'boolean' ||
    !Number.isFinite(result.score) ||
    !Number.isFinite(result.total) ||
    !Number.isInteger(result.revision) ||
    result.revision < 0
  ) {
    throw new Error('서버 조사 응답 형식이 올바르지 않습니다.')
  }

  return result
}
