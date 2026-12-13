import type {
  AccuseResponse, ChatReply, CreateSessionResponse, EvidenceDetail,
  Message, RelationGraph, SessionState, AvailableEvidence, GameEvent, EndingDetails, ReconstructionSelections, ReconstructionResponse,
} from './types'
import { httpApi } from './httpApi'

export interface GameApi {
  createSession(): Promise<CreateSessionResponse>
  completePrologue(sessionId: string): Promise<void>
  getState(sessionId: string): Promise<SessionState>
  /** 다음 챕터로 전환. 선택지가 여러 개면 targetChapter 지정 */
  advanceChapter(sessionId: string, expectedRevision: number, targetChapter?: string): Promise<GameEvent[]>
  /** 챕터 코드별 공개 제목 */
  getChapterTitles(sessionId: string): Promise<Record<string, string>>
  getMessages(sessionId: string, npcId: string): Promise<Message[]>
  sendMessage(sessionId: string, npcId: string, text: string): Promise<ChatReply>
  presentEvidence(sessionId: string, npcId: string, evidenceIds: string[], question?: string): Promise<ChatReply>
  getEvidence(sessionId: string, evidenceId: string): Promise<EvidenceDetail>
  getAvailableEvidence(sessionId: string): Promise<AvailableEvidence[]>
  collectEvidence(sessionId: string, evidenceId: string): Promise<GameEvent[]>
  getRelations(sessionId: string): Promise<RelationGraph>
  accuse(sessionId: string, suspectId: string, evidenceIds: string[]): Promise<AccuseResponse>
  getEnding(sessionId: string): Promise<EndingDetails>
  giveUp(sessionId: string): Promise<AccuseResponse>
  reconstruct(sessionId: string, selections: ReconstructionSelections): Promise<ReconstructionResponse>
  /** 힌트 1단계. 서버가 준 안내 문장만 돌려준다 */
  getHint(sessionId: string): Promise<string>
  /** 엔딩 이미지 주소 목록(게임 종료 후). 이미지 없는 엔딩은 빈 배열 */
  getEndingImages(sessionId: string): Promise<string[]>
  /** 민감 기록 열람 동의 (서버가 동의 가능하다고 할 때만) */
  giveConsent(sessionId: string): Promise<void>
}

export const api: GameApi = httpApi
