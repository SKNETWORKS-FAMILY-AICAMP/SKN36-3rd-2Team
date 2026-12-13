# CASE-001 V2 Workstream A — NPC 대화·증거 획득 검증 보고서

작성일: 2026-12-13
브랜치: `feature/npc-investigation-experience`
범위: Workstream A만 구현. B~G는 구현 대상과 선행 조건만 정리.

## 적용 범위

- NPC 자료 확보 버튼의 표시 조건을 클라이언트의 챕터 매핑만으로 결정하지 않고, 서버 `GET /games/{session_id}/locations`의 현재 action availability를 사용하도록 변경했다.
- 세션 ID, NPC, 챕터, revision이 조회 시점의 화면 상태와 모두 일치할 때만 버튼을 표시한다.
- NPC 전환·revision 변경 중 이전 locations 응답이 새 화면을 덮지 않도록 250ms 지연, 요청 취소 플래그, 응답 시점 재검증을 적용했다.
- `사건 당일 누구와 함께 있었나요?` 등 동행 질문을 기존 승인 알리바이 활동 인텐트로 정규화했다. 새 사실·새 공개 권한·새 승인 문구는 추가하지 않았다.
- 기존 증거 반응, E26/E30 보호, NPC 획득 계약, 추리 및 엔딩 판정은 변경하지 않았다.

=== NPC DIALOGUE ===

NPC COVERAGE: 기존 10인 NPC 라우팅·승인 응답 선택기를 유지했다. 비공개 데이터가 없는 환경이므로 10인 실제 대화 내용 확장은 수행하지 않았다.

QUESTION NORMALIZATION: 동행 질문 3개 회귀 케이스를 추가했다. 기존 장소·행동·알리바이·관계 질문의 전체 일치 원칙을 유지한다.

TEMPORAL CONTEXT: 기존 날짜/시점 grounding과 승인 응답 선택을 재사용한다. 새로운 날짜·사건 사실은 추가하지 않았다.

EVIDENCE GROUNDING: 기존 `resolve_evidence_reaction`, 승인된 NPC response contract, 획득 policy를 그대로 사용한다. 이번 범위에서 근거 없는 답변이나 임의 증거 지급 경로는 만들지 않았다.

C10 AUDIT DIALOGUE: NOT TESTED. C10의 실제 승인 카드와 private source가 이 체크아웃에 없어 브라우저·운영 데이터 검증을 수행할 수 없다.

GENERIC REFUSAL RATE: NOT MEASURED. 기준선 및 10인 실제 대화 로그가 없어 수치를 작성하지 않았다.

APPROVED RESPONSE COVERAGE: 동행 질문은 기존 `ALIBI` 승인 인텐트로 연결된다. NPC별 승인 문구의 추가 확장은 private manifest 승인 후 별도 작업으로 남긴다.

=== EVIDENCE ACQUISITION ===

E03: BLOCKED — private acquisition manifest/source 및 실제 세션이 없어 지급 여부를 검증하지 않았다.

E04: BLOCKED — 위와 동일.

E05: BLOCKED — 위와 동일.

E06: BLOCKED — 위와 동일.

E07: BLOCKED — 위와 동일.

PREMATURE ACTION BUTTON: FIXED IN CODE. Chat 화면은 현재 세션의 서버 locations 응답에서 해당 action이 `available=true`일 때만 표시한다. 조회 실패·revision 불일치·NPC/챕터 불일치에서는 숨긴다.

ACQUIRED ACTION BUTTON: 코드 수준에서 서버 availability와 성공 후 refresh 연계를 확인했다. 실제 브라우저에서 획득 전/후 UI 변화는 BLOCKED.

ACTUAL DIALOGUE ACQUISITION: BLOCKED — private dataset 및 운영 실행 환경 부재.

=== RECONSTRUCTION ===

CURRENT FAILURE CAUSE: 기존 Chat 화면은 `NPC_ACTIONS`의 NPC·챕터 매핑만으로 자료 확보 버튼을 렌더링해 서버의 선행 조사·획득 상태보다 먼저 버튼이 노출될 수 있었다. 일부 동행 질문은 정규화 대상이 아니어서 승인 알리바이 응답 경로에 도달하지 못했다.

APPROVED PROOF CONTRACT: 서버 locations/action availability, 기존 NPC 승인 response contract, 기존 evidence acquisition policy를 단일 기준으로 사용한다. 클라이언트에는 비공개 조건을 하드코딩하지 않는다.

VALID RECONSTRUCTION: 이번 체크아웃에서는 실제 사건 진행 상태를 재구성하지 않았다. private manifest/source가 제공되는 격리 실행 환경에서만 E03~E07 및 10인 응답을 재검증해야 한다.

UI IMPROVEMENT PLAN: 버튼은 서버가 허용할 때만 표시하고, 성공·실패 후 세션을 refresh한다. 다음 단계에서는 동일 패턴을 장소/세부 장소/NPC 이동 CTA에 확대하되, 챕터 자동 전환이나 추리 자동 제출은 추가하지 않는다.

=== REMAINING V2 PLAN ===

DETECTIVE INTEGRATION: 기존 목표 판정·조사 계획·chapter blocker를 재사용해 현재 실행 가능한 다음 행동만 노출. 예상 파일: `backend/src/crimescene/chat/detective_investigation.py`, 관련 progress/Play UI.

EVIDENCE EXPLORER: 증거 목록·상세·사진·비교 화면의 공개 정책을 서버 응답과 일치시키고, 미획득 제목/이미지를 노출하지 않도록 검증.

RELATION GRAPH: 승인된 관계 데이터만 시각화하고, 해금 전 노드·범인·비공개 시나리오를 클라이언트 번들에 넣지 않음.

CINEMATIC STORY: 기존 챕터/엔딩 판정과 분리된 연출 상태로 설계하고, 실제 사건 진실·보호 콘텐츠를 새로 공개하지 않음.

ENDING IMAGES: private asset 승인 및 배포 계약 확인 후에만 적용. 현재 NOT TESTED.

ENDING REPORT: 실제 추리 결과와 승인된 공개 데이터만 사용. 기존 NORMAL/DEEP 엔딩 조건은 변경하지 않음.

CASE ARCHIVE: 세션 소유권·보호 증거 정책을 유지한 읽기 전용 아카이브로 설계. 운영 데이터 변경은 하지 않음.

=== REGRESSION ===

BACKEND PASSED: 7,125 passed.

BACKEND FAILED: 0.

BACKEND SKIPPED: 226 skipped.

FRONTEND BUILD: PASS (`npm run build`, TypeScript 및 Vite production build).

SPOILER CHECK: PASS (`npm run spoiler`, 의심 문자열 없음).

BROWSER QA: BLOCKED. 현재 체크아웃에 private `.local` dataset, backend `.env`, 운영 연결이 없어 신규 수정본을 실제 브라우저로 실행할 수 없다. 이전 배포본 또는 이전 대화의 플레이 결과를 이번 수정본 PASS로 전이하지 않았다.

GIT DIFF CHECK: PASS (`git diff --check`).

=== RELEASE REQUIREMENTS ===

APPLICATION CODE CHANGE: `Chat.tsx`의 서버 action availability 기반 버튼 게이팅, `npc_question_normalization.py`의 동행 질문 alias, 해당 회귀 테스트.

APPROVED CONTENT CHANGE: 없음. private manifest, NPC 승인 원문, 사건 진실을 변경하거나 추가하지 않았다.

NEW RELEASE REQUIRED: 현재는 필요 여부 판단 전. 사용자 승인 후 private dataset이 있는 격리 환경에서 브라우저 QA를 수행하고, 그 결과에 따라 릴리즈 여부를 결정한다.

PRIVATE DATA BLOCKERS: private source/manifest와 실행 환경이 없어 E03~E07 실제 획득, 10인 NPC 품질, C10 audit, 재구성·엔딩 연출을 검증할 수 없다.

=== FINAL RESULT ===

FIXED ISSUES: 자료 확보 CTA의 조기 노출 및 stale revision 덮어쓰기 가능성, 동행 질문의 승인 알리바이 인텐트 미연결.

REMAINING ISSUES: NPC별 승인 대화 확장, E03~E07 실제 지급, 브라우저 경로 A/B, 재구성·증거 탐색기·관계 그래프·시네마틱·엔딩·아카이브는 후속 Workstream으로 남아 있다.

CHANGED FILES:

- `backend/src/crimescene/chat/npc_question_normalization.py`
- `backend/tests/test_ch01_public_responses_p0.py`
- `frontend/src/screens/Chat/Chat.tsx`
- `CASE001_V2_WorkstreamA_NPC_대화_증거획득_검증보고서_2026-12-13.md`

NEXT WORKSTREAM: 사용자 승인 후 private dataset이 연결된 격리 브라우저에서 A 재검증. 그 다음 B(동료 형사 통합)부터 한 Workstream씩 구현한다.

READY FOR PR: NO — 브라우저 QA 및 private contract 검증이 남아 있으며, 이번 요청 지시에 따라 push/merge/AWS 배포를 수행하지 않았다.
