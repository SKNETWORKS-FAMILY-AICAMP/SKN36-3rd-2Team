# CASE-001 V2 Workstream A.2 — Approved NPC Dialogue Expansion & Evidence Acquisition Recovery

검증일: 2026-12-13 (KST)
대상 브랜치: `feature/npc-investigation-experience`
검증 기준: 최신 `origin/dev` `2df422082cf6df6b67cdc515109e84bf286c93d1` 통합 후 작업 트리
주의: 실제 범인, 비공개 시나리오, 보호 증거의 상세 내용은 기록하지 않는다.

## 검증 범위와 제한

- 사용자가 제공한 AWS Session Manager 읽기 전용 결과를 운영 계약의 입력으로 인정했다.
- 로컬 백엔드·프론트엔드 회귀와 공개 계약 테스트를 현재 코드 기준으로 재실행했다.
- 로컬 private 콘텐츠 서비스 인증 토큰과 승인된 `.local` 콘텐츠가 없어 AWS 내부 계약 원문 조회 및 실제 브라우저 신규 세션 플레이는 수행하지 못했다.
- 증거 지급, 플래그 강제 설정, 운영 DB 수정, API 직접 호출을 통한 진행 우회는 하지 않았다.

## === LEGACY EVIDENCE RECOVERY ===

### E03:

- 제공된 AWS 정적 계약에서는 승인 acquisition route 1개가 확인됐다.
- 로컬 코드에서는 기존 조사 정책과 `prepare_investigation_action`을 재사용하는 경로를 유지했다.
- 실제 브라우저에서 E03 지급까지 진행한 결과는 없어 운영 획득 성공은 `BLOCKED`다.

### E04:

- 제공된 AWS 정적 계약에서는 승인 acquisition route 1개가 확인됐다.
- 같은 증거를 다시 조사하는 요청이 새 상태를 만들지 않는 idempotence 회귀 테스트를 추가했고 통과했다.
- 실제 브라우저 지급은 private 콘텐츠와 실행 환경 부족으로 `BLOCKED`다.

### E05:

- 제공된 AWS 정적 계약에서는 승인 acquisition route 1개가 확인됐다.
- 기존 승인 정책을 재사용하도록 유지했으며 임의의 새 지급 조건은 추가하지 않았다.
- 실제 브라우저 지급은 `BLOCKED`다.

### E06:

- 제공된 AWS 정적 계약에서는 승인 acquisition route 1개가 확인됐다.
- 기존 조사 액션과 revision 검사를 통과해야 하는 구조를 유지했다.
- 실제 브라우저 지급은 `BLOCKED`다.

### REVISION REFRESH:

- `Chat.tsx`의 legacy 목록 갱신 effect에 chapter, revision, active NPC, typing 상태를 포함했다.
- 목록 응답을 적용하기 전에 session/chapter/NPC/revision을 다시 비교하고 stale 응답은 폐기한다.
- NPC 전환·면담 직후의 중복 선택 요청을 debounce하며 409/429/503은 사용자 메시지로 처리한다.
- `test_investigation_http.py`의 stale revision read-only 테스트와 전체 pytest에서 검증했다. `PASS`.

### PRESENTATION HISTORY:

- 증거 제시 이력과 승인 acquisition policy를 서버 상태 기준으로 사용한다.
- 동일 E04 조사 재호출에서 중복 상태가 생성되지 않는지 검증했다. `PASS`.
- 실제 브라우저에서 UI 이력 표시를 확인한 것은 아니므로 화면 표시 자체는 `BLOCKED`다.

### DRAFT STATE:

- 면담 중 typing 상태에서는 legacy 목록을 새로 적용하지 않고, 응답 후 최신 revision에서 다시 조회한다.
- stale 응답이 이전 NPC의 버튼이나 목록을 되살리지 않도록 클라이언트 상태를 폐기한다.
- 실제 브라우저에서 draft를 작성·새로고침·재면담하는 시나리오는 `BLOCKED`다.

### ROOT CAUSE:

- 기존 목록 effect가 revision/active NPC 변화를 충분히 의존하지 않아 이전 응답이 현재 화면에 남을 수 있었다.
- 기존 장소 목록과 NPC별 실제 조사 가능 액션의 공개 계약이 분리되지 않아 NPC CTA가 안정적으로 노출되지 않았다.
- A.1에서 읽기 전용 `/api/games/{session_id}/npc-actions` 계약을 추가했고, A.2에서 legacy refresh의 stale revision 경계를 보강했다.

## === NPC QUALITY ===

### APPROVED RESPONSE EXPANSION:

- 현재 v0.23.0 승인 응답 원문이나 새 사건 사실은 추가하지 않았다.
- `v0.24.0`은 후보 설계 문서만 작성했으며 intent/policy/source hash/콘텐츠 리뷰를 통과하기 전에는 runtime에 적용하지 않는다.
- 기존 intent 재사용, 중복 문장 계약 금지, 승인 source 기반 응답만 허용하는 게이트를 정의했다.

### TEMPORAL CONTEXT:

- 질문에 명시된 `2016년`/`2026년`을 별도 `requested_year`로 파싱한다.
- CH01 외 챕터에서도 명시 연도는 retrieval query와 validation payload에 전달한다.
- 승인 인용문에 요청 연도가 없으면 생성 응답을 거부하는 fail-closed 검증을 추가했다.
- 2016/2026 일치·불일치 회귀 테스트가 통과했다. `PASS`.

### EVIDENCE GROUNDING:

- 질문과 첨부 증거가 서로 무관할 때 기존 알리바이 증거가 되살아나지 않는 회귀 테스트를 추가했다.
- 승인된 evidence/presentation policy와 보호 콘텐츠 차단을 유지한다.
- 실제 private manifest 원문을 로컬에서 읽은 것은 아니므로 운영 source 대조는 `BLOCKED`다.

### C10 AUDIT:

- 제공된 AWS 결과에서 C10의 현재 승인 intent는 ALIBI/RELATIONSHIP만 확인됐다.
- 감사·회계·파일 변경 질문은 신규 승인 후보로만 분리했으며, 답변·증거·보호 구간을 자동 공개하지 않는다.
- C10 감사 콘텐츠의 승인 여부와 E26 Section A 범위는 private contract audit 없이는 확정할 수 없어 `BLOCKED`다.

### DIALOGUE ACQUISITION:

- 제공된 AWS 결과상 E03~E06은 각 1개 승인 route, E07은 route 없음, NPC acquisition contract는 1개로 기록했다.
- 모든 나열 route를 자동 지급하는 코드는 추가하지 않았다.
- 신규 NPC acquisition contract나 E07 route를 만들지 않았다.

### CONTENT APPROVAL BLOCKERS:

- private source 원문, 독립 source hash, manifest 재생성·checksum, 콘텐츠 리뷰 승인 필요.
- E07 공개 및 C10 감사 답변은 현재 승인 전이므로 `BLOCKED`.
- E26/E30 보호 정책과 실제 사건 진실은 후보 콘텐츠에 포함하지 않는다.

## === RELEASE CANDIDATE ===

### CURRENT RELEASE:

- `v0.23.0`
- 사용자가 제공한 운영 계약 결과: Expanded release v0.23.0, consent review v0.23.1, subject review v0.23.2, manifest/catalog checksum PASS.

### PROPOSED RELEASE:

- `v0.24.0` 후보 설계만 작성.
- 운영 manifest 수정, release activation, AWS 배포는 수행하지 않았다.

### E07 APPROVAL:

- 현재 미승인, 승인 route 없음.
- 후보 상태를 `BLOCKED`로 유지하며 자동 공개하지 않는다.

### NEW RESPONSE CONTRACTS:

- runtime에 적용한 신규 승인 응답 계약 없음.
- 후보 문서의 intent 키와 JSON 구조는 설계 검토용이며 v0.23.0에서 허용되지 않는다.

### NEW ACQUISITION CONTRACTS:

- 신규 지급 계약 없음.
- 기존 E19 NPC acquisition contract와 E03~E06의 제공된 정적 route는 기존 승인 정책 검토 대상으로만 취급한다.

### PRIVATE SOURCE REQUIREMENTS:

1. private source 원문과 source/text hash
2. manifest/catalog checksum 및 inherited content version
3. evidence/presentation/NPC stage dependency 부분집합 검증
4. 2016/2026 및 첨부 evidence 불일치 회귀
5. E26/E30 보호 정책·신규 세션·기존 세션 호환성
6. spoiler inspection 및 이전 manifest 롤백본

### COMPATIBILITY:

- 기존 accepted/대화 계약, 챕터·엔딩 판정, 증거 점수·획득 조건, E26/E30 정책을 변경하지 않았다.
- `/npc-actions`는 기존 `/locations`를 대체하지 않고 NPC 조사 CTA 조회를 위한 읽기 전용 계약으로 분리했다.
- stale revision·세션 소유권 검사를 유지한다.

### ROLLBACK PLAN:

- 코드 변경은 해당 작업 커밋을 되돌리고 직전 feature/dev SHA로 복귀한다.
- 운영 콘텐츠는 별도 manifest로 생성·승인하기 전에는 변경하지 않으며, 배포 시 이전 승인 manifest를 복원한다.
- 이번 검증에서 운영 DB·AWS release 상태는 수정하지 않았다.

## === REGRESSION ===

### BACKEND PASSED:

- 전체 backend pytest: **7,135 passed / 226 skipped / 0 failed**
- 실행 시간: 559.35초
- 최신 `origin/dev` `2df4220` fast-forward 통합 후 재실행한 결과다.
- temporal grounding, evidence isolation, investigation HTTP, CH04/inference/NPC 회귀를 전체 suite에 포함해 확인했다.

### BACKEND FAILED:

- 0

### BACKEND SKIPPED:

- 226

### FRONTEND BUILD:

- `npm run build`: `PASS`
- TypeScript compile 및 Vite production build 완료.
- 번들 크기 경고는 기존 최적화 권고이며 빌드 실패는 아니다.

### UI TEST:

- `node frontend/scripts/npc-action-availability-check.mjs`: `PASS`
- positive / acquired / stale revision 계약을 순수 UI 계약으로 확인했다.
- 실제 브라우저 신규 세션·CH01→CH04·NPC 자유 대화·증거 지급·엔딩 플레이: `BLOCKED`.

### SPOILER CHECK:

- `npm run spoiler`: `PASS` — 스포일러 의심 문자열 없음.
- `git diff --check`: `PASS`.

## === FINAL RESULT ===

### CODE FIXES:

- NPC별 읽기 전용 action availability 계약과 세션/챕터/NPC/revision 검사를 추가했다.
- legacy evidence 목록의 stale revision, typing 중 갱신, 409/429/503 오류 처리를 보강했다.
- 명시 연도 temporal grounding과 근거 연도 불일치 차단을 추가했다.
- 무관한 첨부 증거가 기존 주장·획득을 되살리지 않는 회귀 테스트를 추가했다.
- E04 중복 조사 및 stale revision read-only 회귀 테스트를 추가했다.

### CONTENT CHANGES:

- v0.23.0 운영 콘텐츠 변경 없음.
- v0.24.0 후보 문서만 추가했으며 신규 NPC 응답·증거 route·E07 공개를 적용하지 않았다.

### REMAINING BLOCKERS:

- private 콘텐츠 서비스 인증과 승인 원문 부재로 AWS 내부 계약 재검증이 로컬에서 `BLOCKED`.
- 실제 운영 브라우저에서 신규 세션으로 모든 챕터·증거 지급·재방문·엔딩을 플레이한 결과 없음.
- E07 및 C10 감사 영역은 콘텐츠 승인 전.

### NEXT WORKSTREAM:

- Workstream A.3에서 승인된 private source를 사용해 E03~E06 실제 지급, 재면담, 증거 목록 갱신, C10 경계 질문을 브라우저에서 검증한다.
- v0.24.0 후보는 manifest·checksum·보호 정책·rollback 검증 후 별도 승인한다.

### READY FOR PR:

- **NO** — 코드 회귀는 통과했지만 실제 브라우저 QA와 private 콘텐츠 계약 검증이 남아 있다.
- 이번 작업에서는 commit, push, PR 생성, merge, AWS 배포를 수행하지 않았다.
