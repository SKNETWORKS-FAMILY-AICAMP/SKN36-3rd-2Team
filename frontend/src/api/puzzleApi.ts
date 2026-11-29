import { ApiHttpError, post, request } from './httpApi'

// 자금 공백 퍼즐(SC-0202). 정답 판정은 서버만 한다. 프론트는 행을 보여 주고 고른 행을 보낼 뿐이다.

export interface FundGapRow {
  rowId: string
  transactionCode: string
  ledgerAmount: number
  noticeAmount: number
}

export interface FundGapPuzzle {
  puzzleId: string
  revision: number
  completed: boolean
  rows: FundGapRow[]
  /** 퍼즐에 필요한 증거 ID(서버가 접근 권한 확인 뒤에만 줌). 비교 중인 2개와 같을 때만 버튼을 보인다 */
  requiredEvidenceIds?: string[]
}

export interface FundGapResult {
  accepted: boolean
  created: boolean
  completed: boolean
  revision: number
}

const puzzlePath = (sessionId: string) => `/games/${encodeURIComponent(sessionId)}/puzzles/fund-gap`

/** 퍼즐 표. 접근 조건이 안 되면 서버가 403을 준다 */
export const getFundGapPuzzle = (sessionId: string) => request<FundGapPuzzle>(puzzlePath(sessionId))

/** 고른 행 제출. 오답도 200 + accepted:false */
export const submitFundGapPuzzle = (sessionId: string, expectedRevision: number, selectedRowIds: string[]) =>
  request<FundGapResult>(`${puzzlePath(sessionId)}/submit`, post({ expectedRevision, selectedRowIds }))

/** 서버 오류 코드를 플레이어 안내 문장으로 */
export function fundGapErrorText(error: unknown): string {
  const status = error instanceof ApiHttpError ? error.status : 0
  if (status === 403) return '아직 이 자료를 분석할 수 없습니다.'
  if (status === 409) return '게임 상태가 바뀌었습니다. 표를 다시 불러왔으니 다시 제출해 주세요.'
  if (status === 422) return '선택한 행을 확인해 주세요.'
  if (status === 503) return '분석 자료를 준비하고 있습니다. 잠시 후 다시 시도해 주세요.'
  return error instanceof Error ? error.message : '요청에 실패했습니다.'
}
