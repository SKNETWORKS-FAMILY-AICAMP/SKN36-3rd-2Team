# CASE-001 Workstream A.1 — NPC 자료 획득·비공개 계약 검증 보고서

작성일: 2026-12-13
브랜치: `feature/npc-investigation-experience`
범위: Workstream A의 NPC action availability 회귀 수정 및 읽기 전용 private contract 감사 도구 제공.

## 핵심 발견 및 수정

기존 `/games/{session_id}/locations` 응답은 현장 조사 `LOCATION_LAYOUT`만 반환하며, 다음 NPC action은 포함하지 않았다.

- C05 / `inspect-e15-a`
- C09 / `inspect-e16-a`
- C04 / `inspect-e22-a`
- C06 / `inspect-e28-a`

따라서 프론트가 locations의 `available=true`만 확인하면 네 NPC 자료 확인 버튼이 항상 숨겨질 수 있었다.

현장 조사 layout에 NPC action을 섞지 않고 다음 읽기 전용 계약을 추가했다.

`GET /api/games/{session_id}/npc-actions`

응답에는 action ID, NPC ID, `available`, `acquired`, `needsDialogue`, 선택 NPC 일치 여부, 챕터 일치 여부, revision, 공개 잠금 사유만 포함한다. 증거 원문, 내부 flag, private card ID는 반환하지 않는다.

획득 완료 상태는 `acquired=true`, `available=false`로 반환하며, 모든 선행 조건은 기존 `prepare_investigation_action`과 승인 acquisition policy를 재사용한다.

=== NPC ACTION AVAILABILITY ===

CURRENT API CONTRACT: PASS — `/npc-actions`를 현장 locations와 분리해 추가했다. 세션 소유권, 현재 state/revision, 현재 NPC 선택을 서버에서 검증한다.

NPC ACTIONS INCLUDED: PASS — E15, E16, E22, E28 네 action이 계약에 포함된다.

E15 BUTTON: 계약 노출 PASS. private 승인 조건을 충족한 실제 positive 획득은 BLOCKED.

E16 BUTTON: 계약 노출 PASS. private 승인 조건을 충족한 실제 positive 획득은 BLOCKED.

E22 BUTTON: PASS — synthetic 승인 fixture에서 C04 선택 후 `available=true`, 실제 수집 후 `acquired=true/available=false`를 확인했다.

E28 BUTTON: 계약 노출 PASS. private 승인 조건을 충족한 실제 positive 획득은 BLOCKED.

AFTER ACQUISITION: PASS — E22 API 회귀에서 획득 후 버튼을 숨길 수 있는 상태가 반환된다. E15/E16/E28 실제 지급 후 상태는 private runtime에서 재검증해야 한다.

STALE REVISION: PASS — 응답에 revision을 포함하고, Chat은 응답 시점의 세션·NPC·챕터·revision이 모두 일치할 때만 표시한다. frontend contract test에서 stale revision을 거부한다.

POSITIVE UI TEST: PASS — `frontend/scripts/npc-action-availability-check.mjs`가 정상 획득 가능, 획득 완료, stale revision의 표시 조건을 검증한다. React 브라우저 mount는 private runtime 부재로 수행하지 않았다.

=== PRIVATE CONTRACT AUDIT ===

AWS READ-ONLY SCRIPT: 제공됨 — `scripts/validate_private_contracts_readonly.py`. Django 내부 release manifest, E30 consent/subject review, E03~E07 승인·route 수, NPC별 승인 응답 수, E26 정책, 재구성 계약 존재 여부를 요약만 출력한다. 토큰·원문·보호 정답을 출력하지 않고 LLM/DB/API 쓰기를 수행하지 않는다.

Session Manager 실행 예:

```bash
python3 scripts/validate_private_contracts_readonly.py \
  --release-version "${CRIMESCENE_EXPANDED_RELEASE_VERSION:-v0.23.0}" \
  --consent-review-version "${CRIMESCENE_E30_CONSENT_REVIEW_VERSION:-v0.23.1}" \
  --subject-review-version "${CRIMESCENE_E30_SUBJECT_REVIEW_VERSION:-v0.23.2}"
```

토큰은 `DJANGO_CONTENT_SERVICE_TOKEN` 환경 변수 또는 `--token-file`로만 주입한다. 실제 토큰 값은 명령행·로그에 출력하지 않는다.

EVIDENCE COVERAGE: 정적 도구가 private manifest의 승인 증거 수와 acquisition route 수를 집계한다. 이 로컬 체크아웃에서는 private manifest가 없어 실행 결과는 BLOCKED다.

E03: BLOCKED locally — AWS 도구에서 승인 여부·route 수를 확인해야 한다.

E04: BLOCKED locally — AWS 도구에서 승인 여부·route 수를 확인해야 한다.

E05: BLOCKED locally — AWS 도구에서 승인 여부·route 수를 확인해야 한다.

E06: BLOCKED locally — AWS 도구에서 승인 여부·route 수를 확인해야 한다.

E07: BLOCKED locally — 공개 제외 여부와 사유는 private manifest에서만 확인하며, 도구는 원문 사유를 출력하지 않는다.

NPC APPROVED RESPONSE COVERAGE: BLOCKED locally — 도구는 NPC별 contract 수와 intent 수만 집계하며 승인 답변 원문은 출력하지 않는다.

C10 AUDIT: NOT TESTED — private source/manifest 필요.

TEMPORAL CONTEXT: NOT TESTED against private cards — 기존 2016/2026 grounding과 질문 정규화 코드는 유지되며, 실제 승인 카드 커버리지는 AWS 도구에서 수치만 확인한다.

RECONSTRUCTION FAILURE: BLOCKED locally — 도구는 `approved_truth` 및 `proof_axes` 존재 여부만 확인하고 정답 조합은 출력하지 않는다.

=== REGRESSION ===

BACKEND PASSED: 7,128 passed.

BACKEND FAILED: 0.

BACKEND SKIPPED: 226 skipped.

FRONTEND BUILD: PASS — TypeScript 및 Vite production build.

UI TEST: PASS — frontend NPC action contract script. 실제 브라우저 mount는 BLOCKED.

SPOILER CHECK: PASS — 의심 문자열 없음.

GIT DIFF CHECK: PASS.

=== RELEASE DECISION ===

CODE FIX REQUIRED: FIXED — NPC action availability를 locations와 분리하고 획득 후 상태를 표시한다.

CONTENT APPROVAL REQUIRED: YES — E03~E07, NPC 승인 응답, C10 감사 대화, 사건 재구성은 private 승인 계약 검증 후 판단한다.

NEW RELEASE REQUIRED: NOT AUTOMATICALLY — 코드만으로 해결되는 action availability 회귀는 별도 콘텐츠 릴리즈 없이 검토 가능하나, 신규 승인 사실·E07 공개·NPC 카드 추가가 필요하면 별도 release candidate가 필요하다.

REMAINING BLOCKERS: AWS Session Manager에서 읽기 전용 스크립트 실행 필요, private manifest/source 부재, 실제 브라우저 positive path 미검증.

CHANGED FILES:

- `backend/src/crimescene/api/investigation_http.py`
- `backend/src/crimescene/chat/npc_question_normalization.py`
- `backend/tests/test_investigation_http.py`
- `backend/tests/test_ch01_public_responses_p0.py`
- `frontend/src/api/locationApi.ts`
- `frontend/src/screens/Chat/Chat.tsx`
- `frontend/scripts/npc-action-availability-check.mjs`
- `scripts/validate_private_contracts_readonly.py`
- `CASE001_WorkstreamA1_NPC_자료획득_비공개계약_검증보고서_2026-12-13.md`

READY FOR PR: NO — private contract 및 실제 브라우저 검증이 남아 있다. 지시에 따라 PR 생성·merge·AWS 배포는 수행하지 않았다.
