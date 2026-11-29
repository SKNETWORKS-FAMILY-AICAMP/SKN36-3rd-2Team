# Day 8 - 최종 백엔드 API 계약

## 1. 개요

- 이슈: #184
- 검증일: 2026-11-29
- 콘텐츠 버전: case001_1120
- 기준 릴리스: v0.15.0
- 릴리스 범위: LOCAL_INTEGRATION_TEST
- Endpoint: 38개
- OpenAPI Schema: 61개
- [실제 OpenAPI Schema](openapi.json)

본 문서는 실제 FastAPI OpenAPI를 기준으로 작성한다.
Endpoint 존재와 실제 콘텐츠 활성화 여부를 구분한다.

## 2. 구현 및 활성화 상태

| 기능 | 상태 |
|---|---|
| 게임 생성 및 복원 | 구현 |
| NPC 일반 대화 | 구현 |
| 단일 증거 제시 | 구현 |
| 복수 증거 제시 및 note | 계약만 완료 |
| 장소 및 조사 액션 | 구현 |
| Deduction, Hint, Assist | 실제 연동 검증 |
| 스토리 이벤트 및 ACK | 구현 |
| 챕터 이동 | 승인 조건 기반 구현 |
| 자금 공백 퍼즐 | 구현, 정본 승인 대기 |
| requiredEvidenceIds | 응답 추가 완료 |
| 보호 콘텐츠 동의 | 별칭 구현, 승인 대기 |
| 최종 재구성 및 지목 | 원장 승인 대기 |
| 비공개 엔딩 이미지 | 실제 파일 전달 검증 |
| 타임라인 | 계약만 완료 |

## 3. 전체 Endpoint 목록

| Method | Path | Request | Success Response |
|---|---|---|---|
| POST | `/api/games` | - | 201 GameResponse |
| GET | `/api/games/{session_id}` | - | 200 GameResponse |
| POST | `/api/games/{session_id}/accusations` | AccusationRequest | 200 AccusationResponse |
| POST | `/api/games/{session_id}/agents/assist` | AssistRequest | 200 AssistResponse |
| POST | `/api/games/{session_id}/agents/deduction` | DeductionRequest | 200 DeductionResponse |
| POST | `/api/games/{session_id}/agents/hint` | HintRequest | 200 HintResponse |
| POST | `/api/games/{session_id}/chapter/advance` | ChapterAdvanceRequest | 200 GameResponse |
| POST | `/api/games/{session_id}/characters/{character_id}/select` | - | 200 GameResponse |
| POST | `/api/games/{session_id}/chat` | ChatRequest | 200 ChatResponse |
| GET | `/api/games/{session_id}/chats/{character_id}` | - | 200 ChatHistoryResponse |
| POST | `/api/games/{session_id}/consent` | E30ConsentRequest | 200 GameResponse |
| GET | `/api/games/{session_id}/content/overview` | - | 200 GameContentOverviewResponse |
| GET | `/api/games/{session_id}/content/scenes/{scene_id}` | - | 200 GameSceneResponse |
| GET | `/api/games/{session_id}/ending` | - | 200 EndingResponse |
| GET | `/api/games/{session_id}/ending/images` | - | 200 EndingImagesResponse |
| GET | `/api/games/{session_id}/ending/images/{image_index}` | - | 200 |
| GET | `/api/games/{session_id}/evidence` | - | 200 EvidenceListResponse |
| POST | `/api/games/{session_id}/evidence/E30/consent` | E30ConsentRequest | 200 GameResponse |
| GET | `/api/games/{session_id}/evidence/available` | - | 200 EvidenceAvailableResponse |
| GET | `/api/games/{session_id}/evidence/{evidence_id}` | - | 200 EvidenceDetailResponse |
| POST | `/api/games/{session_id}/evidence/{evidence_id}/collect` | - | 200 EvidenceCollectResponse |
| GET | `/api/games/{session_id}/evidence/{evidence_id}/photo` | - | 200 |
| POST | `/api/games/{session_id}/give-up` | RevisionRequest | 200 GiveUpResponse |
| POST | `/api/games/{session_id}/inferences` | InferenceRequest | 200 InferenceResponse |
| POST | `/api/games/{session_id}/investigations/{action_id}` | InvestigationRequest | 200 InvestigationResponse |
| POST | `/api/games/{session_id}/legacy-evidence/{evidence_id}/inspect` | LegacyInspectionRequest | 200 InvestigationResponse |
| GET | `/api/games/{session_id}/locations` | - | 200 InvestigationLocationsResponse |
| GET | `/api/games/{session_id}/objectives` | - | 200 ObjectiveResponse |
| GET | `/api/games/{session_id}/progress` | - | 200 ProgressResponse |
| POST | `/api/games/{session_id}/prologue/complete` | - | 200 GameResponse |
| GET | `/api/games/{session_id}/puzzles/fund-gap` | - | 200 FundGapResponse |
| POST | `/api/games/{session_id}/puzzles/fund-gap/submit` | FundGapSubmitRequest | 200 FundGapSubmitResponse |
| POST | `/api/games/{session_id}/reconstruction` | ReconstructionRequest | 200 ReconstructionResponse |
| GET | `/api/games/{session_id}/relationships` | - | 200 RelationshipResponse |
| POST | `/api/games/{session_id}/scene-completions/sc-0203` | InvestigationRequest | 200 SceneCompletionResponse |
| GET | `/api/games/{session_id}/story-events/pending` | - | 200 PendingStoryEventsResponse |
| GET | `/api/games/{session_id}/story-events/{event_key}` | - | 200 PendingStoryEventResponse |
| POST | `/api/games/{session_id}/story-events/{event_key}/ack` | - | 200 StoryEventAckResponse |

## 4. Endpoint별 Request / Response

### POST /api/games

- Request: -
- Response 201: sessionId: string (required), phase: GamePhase (required), currentChapter: string (required), unlockedChapters: array[string] (required), activeCharacterId: string (required), unlockedCharacters: array[string] (required), collection: CollectionResponse (required), canAccuse: boolean (required), attemptsLeft: integer (required), outcome: string / null (required), revision: integer (required), events: array[object] (required), e30ConsentAvailable: boolean, e30ConsentGranted: boolean

### GET /api/games/{session_id}

- Request: -
- Response 200: sessionId: string (required), phase: GamePhase (required), currentChapter: string (required), unlockedChapters: array[string] (required), activeCharacterId: string (required), unlockedCharacters: array[string] (required), collection: CollectionResponse (required), canAccuse: boolean (required), attemptsLeft: integer (required), outcome: string / null (required), revision: integer (required), events: array[object] (required), e30ConsentAvailable: boolean, e30ConsentGranted: boolean

### POST /api/games/{session_id}/accusations

- Request: suspectId: string (required), expectedRevision: integer (required)
- Response 200: result: AccusationStatus (required), attemptsLeft: integer (required), game: GameResponse (required)

### POST /api/games/{session_id}/agents/assist

- Request: expectedRevision: integer (required), message: string (required), level: integer
- Response 200: deduction: DeductionResponse (required), hint: HintResponse (required), revision: integer (required)

### POST /api/games/{session_id}/agents/deduction

- Request: expectedRevision: integer (required), message: string (required)
- Response 200: agentType: string (required), text: string (required), sourceIds: array[string] (required), status: string (required), verdict: string (required), contradiction: string (required), revision: integer (required)

### POST /api/games/{session_id}/agents/hint

- Request: expectedRevision: integer (required), level: integer
- Response 200: agentType: string (required), text: string (required), sourceIds: array[string] (required), level: integer (required), status: string (required), chapter: string (required), collectedCount: integer (required), suggestedCharacterId: string / null (required), revision: integer (required)

### POST /api/games/{session_id}/chapter/advance

- Request: expectedRevision: integer (required), targetChapter: string / null
- Response 200: sessionId: string (required), phase: GamePhase (required), currentChapter: string (required), unlockedChapters: array[string] (required), activeCharacterId: string (required), unlockedCharacters: array[string] (required), collection: CollectionResponse (required), canAccuse: boolean (required), attemptsLeft: integer (required), outcome: string / null (required), revision: integer (required), events: array[object] (required), e30ConsentAvailable: boolean, e30ConsentGranted: boolean

### POST /api/games/{session_id}/characters/{character_id}/select

- Request: -
- Response 200: sessionId: string (required), phase: GamePhase (required), currentChapter: string (required), unlockedChapters: array[string] (required), activeCharacterId: string (required), unlockedCharacters: array[string] (required), collection: CollectionResponse (required), canAccuse: boolean (required), attemptsLeft: integer (required), outcome: string / null (required), revision: integer (required), events: array[object] (required), e30ConsentAvailable: boolean, e30ConsentGranted: boolean

### POST /api/games/{session_id}/chat

- Request: question: string (required), presentedEvidenceId: string / null
- Response 200: characterId: string (required), display_text: string (required), game: GameResponse (required)

### GET /api/games/{session_id}/chats/{character_id}

- Request: -
- Response 200: sessionId: string (required), characterId: string (required), messages: array[ChatMessageResponse] (required)

### POST /api/games/{session_id}/consent

- Request: expectedRevision: integer (required), consent: boolean (required)
- Response 200: sessionId: string (required), phase: GamePhase (required), currentChapter: string (required), unlockedChapters: array[string] (required), activeCharacterId: string (required), unlockedCharacters: array[string] (required), collection: CollectionResponse (required), canAccuse: boolean (required), attemptsLeft: integer (required), outcome: string / null (required), revision: integer (required), events: array[object] (required), e30ConsentAvailable: boolean, e30ConsentGranted: boolean

### GET /api/games/{session_id}/content/overview

- Request: -
- Response 200: caseId: string (required), title: string (required), chapters: array[ContentChapterResponse] (required)

### GET /api/games/{session_id}/content/scenes/{scene_id}

- Request: -
- Response 200: sceneId: string (required), chapter: string (required), title: string (required), sceneText: string (required)

### GET /api/games/{session_id}/ending

- Request: -
- Response 200: outcome: string (required), title: string (required), message: string (required), deepEligible: boolean (required), truth: EndingTruthResponse / null (required), game: GameResponse (required)

### GET /api/games/{session_id}/ending/images

- Request: -
- Response 200: endingCode: string (required), images: array[EndingImageItem] (required)

### GET /api/games/{session_id}/ending/images/{image_index}

- Request: -

### GET /api/games/{session_id}/evidence

- Request: -
- Response 200: items: array[EvidenceItemResponse] (required), collectedCount: integer (required), totalCount: integer (required)

### POST /api/games/{session_id}/evidence/E30/consent

- Request: expectedRevision: integer (required), consent: boolean (required)
- Response 200: sessionId: string (required), phase: GamePhase (required), currentChapter: string (required), unlockedChapters: array[string] (required), activeCharacterId: string (required), unlockedCharacters: array[string] (required), collection: CollectionResponse (required), canAccuse: boolean (required), attemptsLeft: integer (required), outcome: string / null (required), revision: integer (required), events: array[object] (required), e30ConsentAvailable: boolean, e30ConsentGranted: boolean

### GET /api/games/{session_id}/evidence/available

- Request: -
- Response 200: items: array[EvidenceAvailableItemResponse] (required)

### GET /api/games/{session_id}/evidence/{evidence_id}

- Request: -
- Response 200: id: string (required), title: string (required), body: string / null (required), holderId: string (required), acquiredBy: string / null (required), confirmedRelations: array[object] (required), documents: array[EvidenceDocumentResponse]

### POST /api/games/{session_id}/evidence/{evidence_id}/collect

- Request: -
- Response 200: evidenceId: string (required), created: boolean (required), collectedCount: integer (required), totalCount: integer (required), newlyUnlockedCharacters: array[string] (required), game: GameResponse (required)

### GET /api/games/{session_id}/evidence/{evidence_id}/photo

- Request: -
- Query: thumbnail (boolean)

### POST /api/games/{session_id}/give-up

- Request: expectedRevision: integer (required)
- Response 200: ending: string (required), revision: integer (required)

### POST /api/games/{session_id}/inferences

- Request: evidenceIds: array[string] (required), expectedRevision: integer (required)
- Response 200: accepted: boolean (required), created: boolean (required), inferenceIds: array[string] (required), revision: integer (required)

### POST /api/games/{session_id}/investigations/{action_id}

- Request: expectedRevision: integer (required)
- Response 200: evidenceId: string (required), created: boolean (required), score: integer (required), total: integer (required), revision: integer (required)

### POST /api/games/{session_id}/legacy-evidence/{evidence_id}/inspect

- Request: expectedRevision: integer (required), presentedEvidenceId: string / null, presentedEvidenceIds: array[string] / null
- Response 200: evidenceId: string (required), created: boolean (required), score: integer (required), total: integer (required), revision: integer (required)

### GET /api/games/{session_id}/locations

- Request: -
- Response 200: currentChapter: string (required), revision: integer (required), locations: array[LocationItemResponse] (required)

### GET /api/games/{session_id}/objectives

- Request: -
- Response 200: items: array[ObjectiveItem] (required)

### GET /api/games/{session_id}/progress

- Request: -
- Response 200: collection: CollectionResponse (required), collectedCount: integer (required), totalCount: integer (required), collectionRate: number (required), canAccuse: boolean (required), attemptsLeft: integer (required)

### POST /api/games/{session_id}/prologue/complete

- Request: -
- Response 200: sessionId: string (required), phase: GamePhase (required), currentChapter: string (required), unlockedChapters: array[string] (required), activeCharacterId: string (required), unlockedCharacters: array[string] (required), collection: CollectionResponse (required), canAccuse: boolean (required), attemptsLeft: integer (required), outcome: string / null (required), revision: integer (required), events: array[object] (required), e30ConsentAvailable: boolean, e30ConsentGranted: boolean

### GET /api/games/{session_id}/puzzles/fund-gap

- Request: -
- Response 200: puzzleId: string (required), revision: integer (required), completed: boolean (required), rows: array[FundGapRow] (required), requiredEvidenceIds: array[string] (required)

### POST /api/games/{session_id}/puzzles/fund-gap/submit

- Request: expectedRevision: integer (required), selectedRowIds: array[string] (required)
- Response 200: accepted: boolean (required), created: boolean (required), completed: boolean (required), revision: integer (required)

### POST /api/games/{session_id}/reconstruction

- Request: expectedRevision: integer (required), selections: object (required)
- Response 200: accepted: boolean (required), created: boolean (required), revision: integer (required)

### GET /api/games/{session_id}/relationships

- Request: -
- Response 200: nodes: array[RelationshipNodeResponse] (required), edges: array[RelationshipEdgeResponse] (required)

### POST /api/games/{session_id}/scene-completions/sc-0203

- Request: expectedRevision: integer (required)
- Response 200: sceneId: string (required), created: boolean (required), characterId: string (required), presentedEvidenceId: string (required), dialogue: array[string] (required), revision: integer (required)

### GET /api/games/{session_id}/story-events/pending

- Request: -
- Response 200: items: array[PendingStoryEventResponse] (required)

### GET /api/games/{session_id}/story-events/{event_key}

- Request: -
- Response 200: eventKey: string (required), chapter: string (required), title: string (required), text: string (required)

### POST /api/games/{session_id}/story-events/{event_key}/ack

- Request: -
- Response 200: eventKey: string (required), acknowledged: boolean (required), created: boolean (required), revision: integer (required)


## 5. 공통 인증 및 세션 정책

- 브라우저 쿠키 기반 세션 소유권 검증
- HttpOnly 쿠키 사용
- SameSite=Lax
- 쿠키 유효기간 7일
- 기존 소유권 쿠키 및 세션별 소유권 쿠키 지원
- 프론트엔드 fetch credentials: include 적용
- HTTPS 배포 시 Secure 쿠키 적용
- 세션 ID만으로 다른 플레이어의 게임에 접근할 수 없음

현재 개발 CORS 허용 주소:

- http://localhost:5173
- http://127.0.0.1:5173

허용 Method는 GET, POST이며
Content-Type 헤더 및 credentials를 허용한다.

운영 배포에서는 동일 Origin Reverse Proxy 구성을 권장한다.
운영 CORS 및 HTTPS 구성은 #185에서 별도로 검증한다.

Django 내부 콘텐츠 API, MCP Server, Qdrant, Neo4j,
Ollama는 프론트엔드의 직접 호출 대상이 아니다.

## 6. Revision 및 콘텐츠 버전

- expectedRevision이 필요한 요청은 최신 서버 revision 전달
- 클라이언트에서 revision 임의 증가 금지
- HTTP 409 발생 시 최신 상태 재조회
- 상태 변경 요청의 무조건적인 자동 재시도 금지
- NPC 대화 API는 현재 expectedRevision을 입력받지 않음
- 대화 처리의 서버 내부 상태 충돌 검증은 별도로 유지
- 콘텐츠 버전은 서버가 관리하며 클라이언트 지정 금지
- 현재 GameResponse에 contentVersion 필드는 없음

## 7. 주요 연동 예시

아래 경로는 /api/games/{session_id} 기준이다.

### NPC 대화

POST /chat

    {
      "question": "사건 당시 어디에 계셨나요?"
    }

단일 증거 제시:

    {
      "question": "이 자료에 대해 설명해 주세요.",
      "presentedEvidenceId": "<collected-evidence-id>"
    }

question은 공백 제거 후 1~200자 범위이다.

응답은 characterId, display_text, game을 포함한다.

evidenceIds 및 note는 현재 허용되지 않으며
추가 필드 전송 시 HTTP 422가 발생할 수 있다.

복수 증거 제시 활성화는 #215 후속 구현을 기준으로 한다.

### 챕터 이동

POST /chapter/advance

    {
      "expectedRevision": 5,
      "targetChapter": "CH02"
    }

실제 챕터 전환 가능 여부는 서버가 검증한다.

### 현장 조사

POST /investigations/{action_id}

    {
      "expectedRevision": 6
    }

created=true는 신규 획득을 의미한다.
응답의 revision 및 score를 반영하고
관련 상태를 다시 조회한다.

### Agent

POST /agents/deduction

    {
      "expectedRevision": 7,
      "message": "확보한 증거를 분석해 주세요."
    }

POST /agents/hint

    {
      "expectedRevision": 7,
      "level": 2
    }

POST /agents/assist

    {
      "expectedRevision": 7,
      "message": "다음 조사 방향을 알려 주세요.",
      "level": 2
    }

Agent API는 읽기 전용이며 게임 상태를 변경하지 않는다.

### 자금 공백 퍼즐

GET /puzzles/fund-gap

응답 필드:

- puzzleId
- revision
- completed
- rows
- requiredEvidenceIds

requiredEvidenceIds는 서버의 접근 조건을 통과한 경우에만
반환되며 프론트 비교 화면의 버튼 표시 조건으로 사용한다.

프론트에서는 관련 증거 ID를 하드코딩하지 않는다.

POST /puzzles/fund-gap/submit

    {
      "expectedRevision": 9,
      "selectedRowIds": ["ROW-001"]
    }

행 ID는 실제 GET 응답을 사용한다.
위 값은 요청 형식 설명용 예시이며 정답이 아니다.

응답:

- accepted: 정답 판정
- created: 신규 완료 처리
- completed: 현재 완료 상태
- revision: 최신 서버 Revision

오답도 HTTP 200과 accepted=false를 반환한다.
정답 판정은 서버에서만 수행한다.

현재 실제 퍼즐 정본이 승인되지 않아
선행 조건 충족 후에도 HTTP 503이 반환된다.

### 보호 콘텐츠 동의

POST /consent

    {
      "expectedRevision": 10,
      "consent": true
    }

응답은 GameResponse이다.
기존 증거 ID 포함 동의 주소도 하위 호환성을 유지한다.

동의 가능 여부는 e30ConsentAvailable,
동의 상태는 e30ConsentGranted를 사용한다.

### 스토리 이벤트

1. GET /story-events/pending
2. GET /story-events/{event_key}
3. POST /story-events/{event_key}/ack
4. 최신 GameResponse 및 대기 이벤트 재조회

### 최종 지목

POST /accusations

    {
      "expectedRevision": 20,
      "suspectId": "<selected-character-id>"
    }

canAccuse와 attemptsLeft를 서버 응답 기준으로 표시한다.

실제 판정 원장 승인 전에는
HTTP 503을 정상적인 추리 실패로 처리하지 않는다.

## 8. 오류 처리

| HTTP | 의미 | 처리 |
|---|---|---|
| 400 | 잘못된 요청 | 입력 확인 |
| 403 | 권한 또는 선행 조건 미충족 | 접근 제한 안내 |
| 404 | 자원 부재 또는 접근 불가 | 세션 및 자원 확인 |
| 409 | Revision 충돌 또는 진행 조건 불충족 | 상태 재조회 |
| 422 | 요청 스키마 오류 | 입력 검증 |
| 502 | 응답 검증 또는 외부 연동 실패 | 오류 안내 |
| 503 | 서비스 또는 승인 콘텐츠 준비 불가 | 준비 중 안내 |
| 504 | 처리 시간 초과 | 상태 확인 후 재시도 안내 |

FastAPI 오류의 detail은 문자열 또는 검증 오류 배열일 수 있다.
모든 오류가 동일한 JSON 구조를 반환한다고 가정하지 않는다.

## 9. Loading, Timeout, Retry

현재 프론트엔드 기준:

- 일반 API Timeout: 15초
- NPC Chat Timeout 기본값: 90초
- Chat Timeout 환경변수: VITE_CHAT_TIMEOUT_MS
- 서버 주소: VITE_API_BASE_URL, 기본값 /api

상태 변경 요청 진행 중 중복 제출을 방지한다.

클라이언트 Timeout이 서버 작업 취소를 보장하지 않는다.
대화, 지목, 조사 요청이 Timeout되면 최신 상태 및 대화 이력을
확인한 뒤 필요한 경우에만 다시 요청한다.

일시적인 GET 네트워크 장애는 제한적으로 재시도할 수 있다.
403, 404, 422는 무조건 자동 재시도하지 않는다.

## 10. 기존 상세 계약 문서

- [동의 API](../day9/01-consent-api-alias.md)
- [장소 접근 계약](../day9/02-investigation-location-access.md)
- [조사 및 진행 계약](../day9/03-investigation-progression.md)
- [NPC 해금](../day9/04-expanded-npc-unlock.md)
- [수사 목표](../day9/05-objective-display-text.md)
- [공통 API](../day9/06-common-api-integration.md)
- [복수 증거 제시 예정 계약](../day9/07-multi-evidence-chat-contract.md)
- [타임라인 예정 계약](../day9/08-timeline-api-contract.md)
- [재구성 및 엔딩](../day9/09-reconstruction-ending-readiness.md)
- [판정 원장](../day9/10-expanded-case-truth-runtime.md)
- [프론트 통합 가이드](../day9/11-frontend-integration-guide.md)
- [Agent 상세 명세](../day6/03-agent-api-specification.md)
- [자연 플레이 검증](05-natural-gameplay-e2e.md)
- [실제 서비스 통합 검증](06-final-service-integration.md)

충돌하는 내용은 현재 실제 OpenAPI와
최신 구현 상태를 우선한다.

## 11. 변경사항 및 하위 호환성

- FundGapResponse.requiredEvidenceIds 필드 추가
- 기존 퍼즐 응답 필드 유지
- 기존 단일 증거 제시 요청 유지
- 기존 동의 주소 및 신규 별칭 유지
- 기존 GameResponse 필드 유지
- 복수 증거 제시 및 타임라인은 아직 활성화하지 않음

## 12. 검증 결과

| 항목 | 결과 |
|---|---:|
| Endpoint | 38 |
| Schema | 61 |
| 관련 테스트 Passed | 153 |
| Failed | 0 |
| Skipped | 3 |
| 실행 시간 | 79.99초 |

Skip 사유:

- Windows 심볼릭 링크 미지원 1건
- 비공개 이미지 opt-in 비활성화 2건

비공개 이미지는 직전 #183 통합 테스트에서 검증하였다.

## 13. 남은 작업

- 복수 증거 제시 및 note 구현
- 타임라인 구현
- 실제 자금 공백 퍼즐 정본 승인
- 실제 최종 판정 원장 승인
- E30 보호 콘텐츠 승인
- 실제 브라우저 통합 테스트
- 운영 CORS, HTTPS 및 배포 환경 검증

본 문서는 현재 구현 기준 API 계약이며
정식 배포 완료를 의미하지 않는다.

후속 API 구현 시 OpenAPI 및 해당 계약 문서를 함께 갱신한다.
