# CASE-001 V2 Content Expansion — v0.24.0 검토 보고서

## === GIT ===

- BASE SHA: `fb05a421274f7d14c46dd551b98f33a9021f866b` (`origin/dev`의 로컬 확인값)
- BRANCH: `feature/case001-content-expansion-v024`
- HEAD: `3a7a97d`
- WORKSTREAM A~F: 보존됨. 현재 HEAD는 `origin/dev`를 포함하고 Workstream B~F 커밋 위에 있다.
- EXISTING STASH: `pre-adaptive-guide-rebase-2026-12-12` 보존됨.
- CHANGED FILES: `backend/src/crimescene/api/ending_media_audit.py`, `backend/scripts/audit_relationship_graph_runtime_readonly.py`, `backend/tests/test_ending_media_audit.py`, `backend/tests/test_relationship_graph_runtime_audit.py`, 본 보고서, NPC coverage matrix.
- NETWORK: `git fetch origin`은 이 환경에서 GitHub DNS 확인 실패로 최신 원격을 재조회하지 못했다. 강제 reset/force push는 수행하지 않았다.

## === NPC COVERAGE ===

- CURRENT APPROVED RESPONSES: AWS 읽기 전용 검증 결과 26개. 실제 답변 원문은 로컬에 없으며, 코드에는 기존 고정 계약·정규화·grounding 경계가 유지된다.
- EXISTING KNOWLEDGE UTILIZATION: 카드 72개를 NPC별 retrieval 후보로 유지한다. 카드 본문을 복사하지 않고, 승인 카드와 응답 계약의 연결은 private source에서 확인해야 한다.
- NEW RESPONSE CANDIDATES: `WORK_CONTEXT`, `ALIBI_FOLLOW_UP`, `HISTORICAL_RECORD`, `CURRENT_CASE_RECORD`, `EVIDENCE_EXPLANATION`, `FOLLOW_UP_REVIEW`, `AUDIT_RECORD`, `FILE_CHANGE_RECORD`는 후보 설계명일 뿐 승인 계약이 아니다.
- INTENT COVERAGE: 관계·직업·알리바이·동행·증거 설명·후속 질문은 기존 정규화와 policy gate를 재사용한다. 미지원 사실은 신규 답변으로 자동 승격하지 않는다.
- TEMPORAL CONTEXT: 2016/2026 문맥을 기존 temporal grounding과 승인 source 범위로 분리한다. 운영 원문 검증 없이 추가 답변을 만들지 않았다.
- EVIDENCE GROUNDING: 실제 첨부 evidence ID·제시 이력·NPC stage가 승인 계약과 일치할 때만 답변/획득 후보가 될 수 있다.
- C10 AUDIT: 현재 승인 인텐트는 `ALIBI`·`RELATIONSHIP`으로 기록한다. 감사·회계·파일 변경 질문은 E26 Section A와 private source 확인 전 `BLOCKED/A`다.
- PRIVATE SOURCE REQUIREMENTS: NPC 카드·답변 원문, source hash, 공개 챕터·stage, 선행 증거·제시 조건, 획득 이벤트 및 E30 독립 승인이 필요하다.

상세 분류는 [v0.24.0 NPC Coverage Matrix](docs/CASE001_V2_v0.24.0_NPC_Coverage_Matrix.md)에 기록했다.

## === EVIDENCE ACQUISITION ===

- E03: 승인 manifest 기준 정상 route 1개가 보고되었으나, private runtime 대화 지급은 `BLOCKED`.
- E04: 승인 manifest 기준 정상 route 1개가 보고되었으나, private runtime 대화 지급은 `BLOCKED`.
- E05: 승인 manifest 기준 정상 route 1개가 보고되었으나, private runtime 대화 지급은 `BLOCKED`.
- E06: 승인 manifest 기준 정상 route 1개가 보고되었으나, private runtime 대화 지급은 `BLOCKED`.
- E07 APPROVAL REVIEW: 미승인·획득 route 없음. 자동 공개·점수 반영·보유 NPC 추정 없음.
- DIALOGUE ACQUISITION CANDIDATES: E19의 기존 승인 계약만 runtime 계약으로 취급한다. 그 외 후보 목록은 검토용이며 자동 승인하지 않는다.
- E30 PROTECTION: 일반 manifest와 분리된 동의·대상자 승인 구조를 유지한다.

## === CONTENT RELEASE ===

- CURRENT RELEASE: `v0.23.0` (제공된 AWS 감사 결과 기준)
- PROPOSED RELEASE: `v0.24.0` 후보 문서만 작성. 운영 manifest와 v0.23.0 원본은 변경하지 않았다.
- INHERITED CONTRACTS: 기존 evidence, acquisition policy, NPC stage, chapter gate, proof policy, E26/E30 보호 정책을 상속하는 방향이다.
- NEW CONTRACTS: 승인 완료된 신규 계약 없음. 후보 intent/schema만 문서화했다.
- SOURCE CHECKSUM: `BLOCKED` — private source 접근 불가.
- MANIFEST CHECKSUM: `BLOCKED` — 운영 Session Manager 재검증 불가.
- APPROVAL STATUS: 콘텐츠 승인 대기. v0.24.0 활성화·운영 배포 없음.

## === AWS AUDIT ===

- RELATION GRAPH: 기존 `audit_relationship_graph_readonly.py --reviewed-export`는 검토된 export용 offline 감사다. 운영 Neo4j 집계를 혼동하지 않도록 `backend/scripts/audit_relationship_graph_runtime_readonly.py`를 추가했다.
- ENDING MEDIA: 경로 이탈·심볼릭 링크·허용 확장자·0바이트/최대 크기 초과 파일은 checksum을 계산하지 않도록 보강했다. 이미지 파일 존재 검증과 HTTP/CloudFront 전달 검증은 분리한다.
- READ ONLY COMMANDS:
  - `python scripts/validate_private_contracts_readonly.py --release-version v0.23.0 --consent-review-version v0.23.1 --subject-review-version v0.23.2`
  - `python -m crimescene.api.ending_media_audit`
  - `python scripts/audit_relationship_graph_runtime_readonly.py`
- ACTUAL RUNTIME VERIFIED: `BLOCKED` — 운영 Python 환경, Neo4j, private 콘텐츠 디렉터리 및 CloudFront 세션을 이 환경에서 확인하지 못했다.

## === COMPATIBILITY ===

- EXISTING SESSIONS: GameState의 optional/default fields와 기존 세션 테스트를 유지한다. DB·운영 세션을 수정하지 않았다.
- INFERENCE HISTORY: 서버가 기록한 `inference_history`만 사용하며, 클라이언트에서 추론을 생성하거나 내부 ID를 공개하지 않는다.
- ROLLBACK COMPATIBILITY: 이번 코드 변경은 읽기 전용 감사 및 테스트 범위이며 schema/content migration이 없다. 이전 애플리케이션 코드로 revert할 때 운영 감사 명령은 별도 파일 삭제/복구 대상이다.
- PROTECTED CONTENT: E07, E26, E27, E29, E30 및 E30 동의·대상자 승인, protected ending media는 변경하지 않았다.

## === REGRESSION ===

- BACKEND PASSED: `7143` (전체 backend pytest)
- BACKEND FAILED: `0`; focused audit/ending regression `22 passed, 1 skipped`
- BACKEND SKIPPED: `227` (전체 backend pytest; Windows symlink fixture 포함 환경 제한 skip)
- FRONTEND BUILD: PASS (`npm run build`, 이번 변경에서 frontend 파일은 수정하지 않음)
- BROWSER QA: `BLOCKED` — Playwright/Chromium 및 private runtime 콘텐츠가 이 환경에 없다. 스크린샷 없음.
- SPOILER CHECK: PASS (`npm run spoiler`); 이번 변경에 private 원문·범인·정답 조합을 추가하지 않았다.

## === FINAL RESULT ===

- IMPLEMENTED: NPC coverage matrix, v0.24.0 후보/승인 경계 문서, 운영 Neo4j aggregate read-only audit, 안전 경로 검증 후 checksum하는 ending media audit, 관련 회귀 테스트.
- APPROVAL REQUIRED: 신규 NPC 응답, C10 감사·회계 답변, E03~E06 실제 대화 지급 확장, E07 공개, 관계·추론 설명 확장은 모두 private source와 승인 필요.
- BLOCKED: private AWS manifest/source 원문, 실제 NPC 대화·획득, Neo4j/CloudFront 런타임, 브라우저 QA.
- REMAINING WORK: Session Manager에서 두 read-only 명령 실행, private contract review, 승인 후보 checksum/manifest 생성, 격리 브라우저에서 실제 대화·획득·엔딩 검증.
- READY FOR CONTENT REVIEW: `PARTIAL` — 구조·정책·후보 문서는 준비되었으나 콘텐츠 승인 전.
- READY FOR PR: `AFTER LOCAL REGRESSION` — 현재 변경은 아직 커밋하지 않았으며 remote push/PR/merge를 수행하지 않았다.
- AWS MODIFICATIONS: `NONE`.

실제 콘텐츠 승인 및 사용자 승인 전 운영 릴리즈 생성·활성화·AWS 배포를 수행하지 않는다.
