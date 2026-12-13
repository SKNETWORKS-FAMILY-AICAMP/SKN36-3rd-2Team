# CASE-001 V2 Workstream C 구현·검증 보고서

## GIT

- BASE SHA: `fb05a421274f7d14c46dd551b98f33a9021f866b`
- BRANCH: `feature/unified-detective-v2`
- Workstream B는 `origin/dev`에 아직 merge되지 않아 B 커밋 `b638820` 위에서 의존성을 보존함
- 기존 stash `pre-adaptive-guide-rebase-2026-12-12`: 보존
- 원격 push, PR, merge, AWS 변경: 수행하지 않음

## OBJECTIVE INTEGRATION

- 독립 Play 목표 팝업 제거
- 목표 목록·진행 중 목표·완료 목표를 동료 형사 패널에 통합
- 완료 목표는 접어서 확인
- 목표 API와 서버 상태 판정은 그대로 재사용
- 서버가 mandatory/optional 분류를 공개하지 않는 목표는 임의 분류하지 않음
- 세션·챕터·revision 변경 시 목표 상태를 다시 조회

## DETECTIVE PARTNER

- 규칙 기반 안내를 LLM fallback 전용이 아니라 패널의 상시 구조화 영역으로 표시
- 서버 revision별 안내 1회 조회, stale 응답 폐기, 세션 변경 시 상태 초기화
- 일반 LLM 응답 성공 여부와 규칙 안내를 분리
- Level 1 조사 방향, Level 2 조사 대상, Level 3 구체적 행동 힌트 구현
- 실제 공개된 장소·NPC·수사 기록·최종 추리로 이동하는 버튼 연결
- CH04 준비 상태, blocker, 이전 챕터 재방문 안내 표시
- 안내 요청은 규칙 API만 사용하며 LLM 호출을 추가하지 않음

## INVESTIGATION UX

- TopNav를 현장 조사 / NPC 면담 / 수사 기록 / 최종 추리로 단순화
- 수사 기록 메뉴에서 증거함, 관계도, 저장 진술, 타임라인, 메모로 이동
- `/play?tool=timeline` 등 기록 이동 상태를 복원
- 기존 Evidence Explorer, inferenceHistory, Reconstruction Wizard, NPC 자유 대화는 유지
- 자동 질문·증거 제시·추론 제출·챕터 전환은 수행하지 않음

## REGRESSION

- Backend 집중 회귀: **57 passed / 0 failed**
- 기존 최종 Backend 회귀(Workstream B 변경 포함): **7136 passed / 226 skipped / 0 failed**
- TypeScript 및 Production build: **PASS**
- Unified detective 계약 검사: **PASS**
- Evidence/재구성 계약 검사: **PASS**
- Spoiler inspection: **PASS**
- `git diff --check`: **PASS**

## VISUAL QA

- synthetic mock server 및 Vite 실행: 준비 완료
- CUA 브라우저의 localhost 접근: `ERR_CONNECTION_TIMED_OUT`
- Desktop/Laptop/Tablet/Mobile 실제 렌더링 및 키보드 조작: **BLOCKED**
- 실제 스크린샷: 없음
- private runtime 플레이: **BLOCKED**

## 정책 보존

- 범인·사건 진실·증거 배점·증거 획득 조건·챕터 해금·재구성 정답·지목 판정·엔딩·E26/E30·운영 DB/AWS는 변경하지 않음
- 기존 규칙 기반 조사 엔진과 승인된 진행 API를 재사용함
- mock 데이터는 synthetic 자료만 사용함

## REMAINING WORK

- 실제 브라우저 네 viewport 렌더링 및 overflow/키보드 검증
- private runtime에서 NPC 자유 대화·추천 이동·CH04 재방문 실제 검증
- 목표 API가 mandatory/optional 공개 분류를 제공할 경우 해당 표시 확장
