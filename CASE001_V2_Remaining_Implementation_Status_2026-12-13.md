# CASE-001 V2 Remaining Implementation — 진행 보고서

검증일: 2026-12-13 (KST)
브랜치: `feature/npc-investigation-experience`
기준 SHA: `2df422082cf6df6b67cdc515109e84bf286c93d1` (`origin/dev`와 일치)
원칙: 기존 판정·엔딩·보호 정책·운영 콘텐츠를 변경하지 않고, 현재 작업 트리에 구현 가능한 변경만 반영했다.

## 공통 제한

- 운영 CloudFront에서 확인한 화면은 기존 배포본이며 현재 로컬 변경분을 실행하는 격리 환경이 아니다.
- private 콘텐츠 서비스 토큰과 승인 원문이 없어 실제 AWS 계약 재조회, E07/C10 신규 승인, 운영 브라우저 전체 플레이는 `BLOCKED`다.
- 증거 지급 강제, 플래그 설정, DB 직접 수정, 정답 조합 하드코딩은 하지 않았다.

## STEP 1

IMPLEMENTED:

- 기존 A.1 `/api/games/{session_id}/npc-actions` 계약을 유지했다.
- NPC·챕터·revision·acquired·available·needsDialogue를 서버 snapshot 기준으로 검증한다.
- legacy evidence 목록 effect에 chapter/revision/active NPC/typing 의존성을 추가했다.
- stale 응답 폐기, debounce, 409/429/503 안내, 중복 E04 조사 idempotence, stale revision read-only 회귀를 유지했다.

CHANGED FILES:

- `backend/src/crimescene/api/investigation_http.py`
- `frontend/src/api/locationApi.ts`
- `frontend/src/api/progressApi.ts`
- `frontend/src/screens/Chat/Chat.tsx`
- `backend/tests/test_investigation_http.py`
- `frontend/scripts/npc-action-availability-check.mjs`

TEST RESULTS:

- NPC action positive/acquired/stale 계약 테스트: `PASS`
- investigation HTTP 및 전체 pytest: `PASS`

ACTUAL BROWSER QA:

- `BLOCKED` — 현재 로컬 private runtime 없음.

BLOCKERS:

- E03~E06 및 E15/E16/E22/E28의 실제 사용자 면담·증거 제시·지급 성공은 운영 브라우저에서 확인하지 못했다.

NEXT STEP:

- private 승인 runtime에서 신규 세션으로 정상 대화·증거 제시 경로를 실행한다.

## STEP 2

IMPLEMENTED:

- 명시 연도 `2016년`/`2026년`을 temporal grounding payload와 retrieval query에 전달한다.
- 승인 인용문에 요청 연도가 없으면 생성 응답을 거부한다.
- 무관한 첨부 증거가 기존 주장·알리바이·획득을 되살리지 않는 회귀를 추가했다.
- 기존 question normalization, intent, approved response fallback, NPC stage/policy 경계를 유지했다.

CHANGED FILES:

- `backend/src/crimescene/chat/npc_temporal_grounding.py`
- `backend/src/crimescene/chat/npc_rag_service.py`
- `backend/src/crimescene/chat/npc_generative_validator.py`
- `backend/tests/test_ch01_dialogue_followup.py`
- `backend/tests/test_issue330_temporal_grounding.py`
- `backend/tests/test_issue406_evidence_claim_isolation.py`

TEST RESULTS:

- temporal/evidence grounding 집중 회귀: `PASS`
- 전체 backend pytest: `7,135 passed / 226 skipped / 0 failed`

ACTUAL BROWSER QA:

- `BLOCKED` — 10명 NPC의 자연어 반복 질문과 실제 승인 답변 coverage는 운영 콘텐츠 없이 확정하지 않았다.

BLOCKERS:

- C10 감사·회계·파일 변경 답변은 현재 승인 intent 범위를 넘으므로 콘텐츠 후보로만 남겼다.

NEXT STEP:

- 승인된 26개 응답과 72개 지식카드 원문을 사용한 NPC별 회귀를 별도 실행한다.

## STEP 3

IMPLEMENTED:

- `v0.24.0` 후보 문서를 작성했다.
- 응답 schema, intent/policy/source hash, 2016/2026 분리, 첨부 증거 불일치, E26/E30 보호, rollback 검증 게이트를 정의했다.

CHANGED FILES:

- `docs/CASE001_V2_v0.24.0_NPC_승인콘텐츠_릴리즈_후보.md`

TEST RESULTS:

- private contract read-only validator: 실행은 read-only로 동작하지만 토큰 부재로 `BLOCKED`.
- 로컬 출력: `LLM_CALLS: 0`, `DATABASE_WRITES: 0`.

ACTUAL BROWSER QA:

- `BLOCKED`.

BLOCKERS:

- E07 승인 원문·획득 route 없음.
- C10 감사 후보의 독립 source 및 E26 Section A 승인 필요.

NEXT STEP:

- 콘텐츠 승인 후 별도 manifest/checksum을 생성하고 v0.24.0 후보 검증을 재실행한다.

## STEP 4

IMPLEMENTED:

- 기존 증거함의 검색·획득 경로 필터·상세 문서 탭·사진 확대·1~3개 비교·추론 제출을 유지했다.
- 관계도에서 공개 근거 증거를 클릭하면 증거함 상세로 이동하도록 연결했다.
- Evidence route query 및 통합 Play initial selection을 지원한다.

CHANGED FILES:

- `frontend/src/screens/Evidence/Evidence.tsx`
- `frontend/src/screens/Relations/Relations.tsx`
- `frontend/src/screens/Relations/Relations.module.css`
- `frontend/src/screens/Play/Play.tsx`
- `frontend/src/screens/embed.ts`
- `frontend/src/api/types.ts`
- `backend/src/crimescene/api/app.py`
- `backend/src/crimescene/api/public_evidence_projection.py`

TEST RESULTS:

- 관계·공개 증거 projection/API 집중 회귀: `18 passed`
- 증거 비교 및 추론 상태 계약은 전체 pytest에서 `PASS`.

ACTUAL BROWSER QA:

- `BLOCKED` — 현재 배포본과 로컬 변경분이 다르다.

BLOCKERS:

- 현재 서버 상태에는 실제 획득 장소·획득 시각·관련 진술·추론 이력의 provenance가 저장되어 있지 않다. 이를 추정해 표시하지 않았다.

NEXT STEP:

- 승인된 acquisition history 계약이 제공되면 증거 상세 provenance 필드를 추가한다.

## STEP 5

IMPLEMENTED:

- 기존 동기·접근·시간·은폐 4축 선택 UI와 서버 `reconstruct` 판정을 유지했다.
- 같은 증거를 여러 항목에 선택할 수 있고, 선택·제거·제출을 단계별로 수행한다.
- 서버 정답 계약과 범인 지목 조건을 변경하지 않았다.

CHANGED FILES:

- 기존 `frontend/src/screens/Accuse/Accuse.tsx` 및 서버 reconstruction 계약 보존.

TEST RESULTS:

- reconstruction/four_axes/accusation 회귀: 전체 pytest `PASS`.

ACTUAL BROWSER QA:

- `BLOCKED`.

BLOCKERS:

- 항목별 공개 피드백을 위한 추가 승인 문구는 정답 조합을 노출하지 않는 별도 계약이 필요하다.

NEXT STEP:

- private runtime에서 실패·재선택·완료·지목 전 안내를 확인한다.

## STEP 6

IMPLEMENTED:

- 기존 목표 API와 동료 형사 가이드 엔진을 재사용한다.
- 구조화된 목표·추천 행동과 자유형 동료 형사 대화를 별도 경로로 유지한다.
- 행동 추천은 실제 이동·조사 가능한 target만 반환하도록 기존 계약을 유지한다.

CHANGED FILES:

- 기존 `frontend/src/components/DetectivePartner.tsx`, `frontend/src/components/DetectiveOllamaChat.tsx`, `frontend/src/api/objectiveApi.ts` 보존.

TEST RESULTS:

- 목표·CH04·동료 형사 회귀: 전체 pytest `PASS`.
- LLM 없이 규칙 기반 안내를 사용하는 계약 유지.

ACTUAL BROWSER QA:

- `BLOCKED`.

BLOCKERS:

- 실제 화면 이동과 중복 추천 여부는 운영 세션에서 확인해야 한다.

NEXT STEP:

- 신규 세션과 챕터 재방문 경로에서 추천 버튼의 실제 이동을 확인한다.

## STEP 7

IMPLEMENTED:

- Play 화면의 현장 조사·NPC 면담·증거·인물·진술·타임라인·노트·동료 형사 도구 통합을 유지한다.
- 동일 기능을 별도 화면과 통합 화면에서 재사용한다.

CHANGED FILES:

- 기존 `frontend/src/screens/Play/Play.tsx` 및 관련 CSS 보존.

TEST RESULTS:

- TypeScript 및 production build `PASS`.

ACTUAL BROWSER QA:

- `BLOCKED` — 데스크톱·모바일 캡처를 현재 수정본으로 수행할 격리 브라우저가 없다.

BLOCKERS:

- 모바일 실제 화면 기준의 간격·overflow 판단은 캡처 가능한 QA 환경이 필요하다.

NEXT STEP:

- private staging URL 또는 로컬 full-stack QA 환경에서 viewport별 캡처를 수행한다.

## STEP 8

IMPLEMENTED:

- 서버 공개 관계 edge에 확보된 공개 근거만 `evidenceIds`로 연결했다.
- protected E26/E30 및 미획득 증거 ID는 관계도 근거 링크로 반환하지 않는다.
- 관계도 상세에서 관련 증거함으로 이동할 수 있다.

CHANGED FILES:

- `backend/src/crimescene/api/app.py`
- `backend/src/crimescene/api/public_evidence_projection.py`
- `frontend/src/api/types.ts`
- `frontend/src/screens/Relations/Relations.tsx`
- `frontend/src/screens/Relations/Relations.module.css`

TEST RESULTS:

- 관계·공개 증거 API 집중 회귀: `18 passed`.
- 세션 소유권·read-only·protected relation 회귀: `PASS`.

ACTUAL BROWSER QA:

- `BLOCKED`.

BLOCKERS:

- Neo4j 원본 관계와 private evidence source의 운영 대조는 수행하지 않았다.

NEXT STEP:

- 공개 관계가 표시되는 실제 세션에서 edge→evidence detail 이동을 확인한다.

## STEP 9

IMPLEMENTED:

- StoryEventOverlay 사건 기록과 챕터 전환 dialog를 viewport 전체로 확장했다.
- 챕터 전환에서 중앙 패널 대신 전체 배경 이미지·하단 그라데이션 대사 영역을 사용한다.
- StoryHistory archive도 전체 화면으로 확장했다.
- 기존 타이핑·이전/다음·나중에 보기·확인 처리·키보드·포커스 흐름은 유지했다.

CHANGED FILES:

- `frontend/src/components/StoryEventOverlay.module.css`

TEST RESULTS:

- TypeScript/production build `PASS`.
- spoiler inspection `PASS`.

ACTUAL BROWSER QA:

- `BLOCKED` — 운영 탭은 기존 배포본이며 local 수정본을 로드하지 않았다.

BLOCKERS:

- 데스크톱·모바일 실제 캡처 검증 필요.

NEXT STEP:

- local full-stack 또는 staging에서 CH01~CH04 전환 장면을 캡처한다.

## STEP 10

IMPLEMENTED:

- Final의 VisualNovelDialogue에 cinematic 모드를 명시적으로 활성화했다.
- 엔딩 대화를 전체 화면 배경과 하단 그라데이션 대사 레이아웃으로 표시한다.
- 엔딩 이미지 URL·세션 소유권·Content-Type·protected image 서버 검증 로직은 기존 구현을 유지한다.
- 이미지 실패 시 재시도 UI를 유지한다.

CHANGED FILES:

- `frontend/src/screens/Final/Final.tsx`
- `frontend/src/components/VisualNovelDialogue.module.css`

TEST RESULTS:

- production build `PASS`.
- 기존 ending image 보안·소유권 회귀는 전체 pytest `PASS`.

ACTUAL BROWSER QA:

- `BLOCKED` — 현재 배포본에서 확인한 것은 이전 엔딩 결과 화면이며 local cinematic 변경과 동일하지 않다.

BLOCKERS:

- private ending image 파일과 CloudFront 전달 상태의 현재 운영 검증이 필요하다.

NEXT STEP:

- 각 엔딩 코드별 image metadata/HTTP Content-Type/실제 렌더링을 읽기 전용으로 확인한다.

## STEP 11

IMPLEMENTED:

- 기존 Final 최종 사건 보고서를 유지한다.
- 서버가 저장한 결과, 확보 증거, 수집 점수, 지목 횟수, 놓친 단서 개수만 표시한다.
- 저장되지 않은 플레이 시간·통계를 추정하지 않는다.

CHANGED FILES:

- 기존 `frontend/src/screens/Final/Final.tsx` 보고서 구현 보존.

TEST RESULTS:

- ending/report 회귀: 전체 pytest `PASS`.

ACTUAL BROWSER QA:

- `BLOCKED`.

BLOCKERS:

- 종료 세션별 실제 FULL/DEEP/ESTIMATED/실패 결과 화면은 운영 승인 세션에서 확인해야 한다.

NEXT STEP:

- 서버가 반환한 각 공개 엔딩 유형을 실제 신규 세션으로 검증한다.

## STEP 12

IMPLEMENTED:

- Final에 사건 기록 보관함 다시 보기 버튼을 추가했다.
- StoryHistory에 `readOnly` 모드를 추가해 종료 세션에서 pending 기록을 확인 처리하지 않는다.
- 종료·지목 단계 Chat 화면은 읽기 전용으로 전환되어 새 질문·증거 제시·증거 획득 요청을 비활성화한다.

CHANGED FILES:

- `frontend/src/components/StoryHistory.tsx`
- `frontend/src/screens/Final/Final.tsx`
- `frontend/src/screens/Chat/Chat.tsx`

TEST RESULTS:

- TypeScript/production build `PASS`.
- 종료 세션 변경 API 차단은 기존 백엔드 정책과 전체 pytest에서 `PASS`.

ACTUAL BROWSER QA:

- `BLOCKED`.

BLOCKERS:

- 종료 세션에서 증거·대화·추론·관계·타임라인을 모두 묶은 archive의 실제 사용성은 브라우저 검증이 필요하다.

NEXT STEP:

- 종료된 실제 세션에서 각 기록을 다시 열고 수정 요청이 서버로 전송되지 않는지 확인한다.

## STEP 13

IMPLEMENTED:

- 로컬 정적·API·회귀 검증을 최신 dev 통합 후 재실행했다.

CHANGED FILES:

- 위 단계별 변경 파일.

TEST RESULTS:

- 전체 backend pytest: **7,135 passed / 226 skipped / 0 failed**
- 관계·공개 증거 집중 회귀: **18 passed**
- frontend production build: **PASS**
- NPC action UI contract: **PASS**
- spoiler inspection: **PASS**
- `git diff --check`: **PASS**

ACTUAL BROWSER QA:

- `BLOCKED` — 현재 CloudFront 탭은 기존 배포본이며, local 수정본을 실행할 private full-stack 환경이 없다.

BLOCKERS:

- CH00→CH04, CH03→CH02 재방문, E01~E30 정상 획득, NPC 10명 자연어 후속 질문, FULL/DEEP/ESTIMATED/실패 엔딩, 모바일 캡처를 현재 수정본으로 검증하지 못했다.

NEXT STEP:

- 격리된 staging/full-stack 브라우저 QA 환경에서 정상 플레이 경로를 수행한다.

## === NPC DIALOGUE ===

COVERAGE: 기존 승인 응답·지식카드 파이프라인과 A.2 grounding 회귀 유지. 실제 운영 coverage는 `BLOCKED`.
TEMPORAL CONTEXT: 명시 2016/2026 분리 및 불일치 거부 `PASS`.
EVIDENCE GROUNDING: 첨부 evidence 불일치 회귀 `PASS`.
C10 AUDIT: 현재 ALIBI/RELATIONSHIP 승인 범위 외 주제는 후보로만 유지, `BLOCKED`.
GENERIC REFUSAL: 승인 근거가 있는 경우 fallback/grounding 경로 유지. NPC별 실제 브라우저 품질은 `BLOCKED`.

## === EVIDENCE ===

E03: 정적 승인 route는 확인됐지만 실제 지급 `BLOCKED`.
E04: 중복 조사 idempotence `PASS`, 실제 지급 `BLOCKED`.
E05: 정적 승인 route 확인, 실제 지급 `BLOCKED`.
E06: 정적 승인 route 확인, 실제 지급 `BLOCKED`.
E07: 현재 미승인·route 없음, 자동 공개하지 않음.
NPC ACTION BUTTON: 서버 snapshot·stale revision·acquired 제거 계약 `PASS`.
EVIDENCE DETAIL: 승인된 서버 문서·사진·보유 인물·획득 방식만 표시; provenance가 없는 값은 추정하지 않음.
RELATED LINKS: 관계도 edge에서 확보된 공개 evidence detail로 이동 구현.
COMPARISON UI: 기존 1~3개 비교와 추론 제출 UI 유지.

## === RECONSTRUCTION ===

STEP BY STEP UI: 동기·접근·시간·은폐 4축 선택 UI 보존.
APPROVED PROOF CONTRACT: four_axes_v2 서버 판정 유지.
VALID RECONSTRUCTION: 기존 서버 결과와 회귀 PASS.
ACCUSATION READINESS: 기존 canAccuse/CH04 조건 변경 없음.

## === GAME UI ===

DETECTIVE INTEGRATION: 기존 목표·동료 형사 엔진 재사용.
OBJECTIVE INTEGRATION: 기존 objective API와 규칙 기반 안내 유지.
MAIN LAYOUT: Play 통합 도구·현장·면담 레이아웃 유지.
RELATION GRAPH: 공개 edge와 확보 evidence 링크 구현.

## === CINEMATIC ===

CHAPTER FULLSCREEN: CSS 구현 및 build PASS, 브라우저 캡처 `BLOCKED`.
STORY RECORD FULLSCREEN: 사건 기록 dialog/archive viewport 확장 구현, 브라우저 캡처 `BLOCKED`.
ENDING FULLSCREEN: VisualNovelDialogue cinematic 활성화 및 하단 그라데이션 구현, 브라우저 캡처 `BLOCKED`.
ENDING IMAGES: 기존 protected image 서버 검증 유지, 현재 운영 파일·렌더링 재검증 `BLOCKED`.

## === ENDING ARCHIVE ===

FINAL REPORT: 저장된 결과·증거·점수·지목 횟수 기반 보고서 유지.
EVIDENCE EXPLANATION: 서버가 제공하는 문서·사진·관계만 표시.
DIALOGUE HISTORY: StoryHistory 재열람 버튼 추가.
INFERENCE HISTORY: 기존 수사 기록 범위 유지, 별도 새 추론 원문은 생성하지 않음.
READ ONLY ARCHIVE: StoryHistory readOnly 및 종료 Chat read-only 구현.
REPLAY: 기존 재플레이는 신규 세션 생성 경로 유지.

## === RELEASE ===

APPLICATION CHANGES: local working tree only; v0.23.0 운영 콘텐츠·AWS 설정 변경 없음.
CONTENT RELEASE CANDIDATE: v0.24.0 후보 문서만 작성; E07/C10 신규 콘텐츠 미적용.
PRIVATE DATA REQUIREMENTS: 승인 원문, source hash, manifest/checksum, E07 route, C10 계약, ending image 파일 및 CloudFront read-only 검증.
ROLLBACK: 코드 변경 revert와 직전 승인 manifest 복원을 사용하며 운영 배포는 수행하지 않음.

## === REGRESSION ===

BACKEND PASSED: **7,135**
BACKEND FAILED: **0**
BACKEND SKIPPED: **226**
FRONTEND BUILD: **PASS**
BROWSER QA: **BLOCKED** — 현재 배포본과 local 수정본 불일치 및 private runtime 부재.
SPOILER CHECK: **PASS**

## === FINAL RESULT ===

COMPLETED STEPS: 1·2·3(후보 설계)·4(공개 근거 링크)·8·9·10·12의 코드 범위, 기존 5·6·7·11 보존.
PARTIAL STEPS: 4 provenance 확장, 5 공개 피드백, 11/12 종합 archive, 실제 엔딩 이미지·모바일 UI.
BLOCKED STEPS: private 콘텐츠 승인(E07/C10/신규 NPC 답변), 현재 수정본 브라우저 전체 플레이·엔딩 검증.
REMAINING WORK: 격리 staging에서 실제 진행·증거 획득·NPC 대화·엔딩·모바일 캡처를 수행하고, 승인된 v0.24.0 콘텐츠를 별도 manifest로 검증.
COMMIT LIST: 이번 변경은 미커밋 작업 트리에 남아 있으며 기존 stash `pre-adaptive-guide-rebase-2026-12-12`를 보존했다.
READY FOR PR: **NO** — 브라우저 QA 및 private 콘텐츠 검증이 남아 있다.
AWS MODIFICATIONS: **NONE**
