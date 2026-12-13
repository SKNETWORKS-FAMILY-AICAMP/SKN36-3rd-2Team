# CASE-001 V2 Workstream B 구현·검증 보고서

## GIT

- BASE SHA: `fb05a421274f7d14c46dd551b98f33a9021f866b`
- BRANCH: `feature/evidence-reconstruction-v2`
- 원격 push, PR 생성, merge, AWS 변경: 수행하지 않음
- 기존 stash `pre-adaptive-guide-rebase-2026-12-12`: 보존

## Evidence Explorer

- 데스크톱 3영역 레이아웃(목록·상세·맥락) 구현
- 증거 의미를 기록 내용·직접 확인 사실·NPC 주장·검증된 추론·미확정 사항으로 구분
- 실제 provenance가 없는 장소·시각은 추정하지 않고 미기록으로 표시
- 공개된 검증 추론에서만 관련 증거 링크를 제공
- 해금된 NPC, 관계도 근거, 타임라인 이동을 연결
- 모바일에서는 세로 단계 레이아웃으로 전환

## Inference Workspace

- 기존 2~3개 비교 제한과 서버 추론 API를 유지
- 서버가 반환한 `meaning`을 상태별 고정 문구보다 우선 표시
- 서버가 실제 기록한 신규 추론만 `inferenceHistory`로 저장·표시
- 기존 세션의 과거 추론 조합은 임의 생성하지 않음
- 보호 증거가 포함된 조합은 공개 evidence ID를 반환하지 않음
- CH02 자금 공백 퍼즐과 기존 추론 엔진은 변경하지 않음

## Reconstruction

- 동기·접근·시간·은폐·검토의 5단계 wizard 구현
- 각 항목 2~3개 선택, 중복 사용, 선택 제거, 원문 미리보기 지원
- 세션별 localStorage 초안 복원
- 검토 화면에서 누락 항목과 선택 자료를 표시
- 제출은 기존 서버 reconstruction API를 사용하며 정답 판정은 프론트에서 수행하지 않음
- 실패 시 선택을 보존하고 서버의 안전한 안내만 표시
- 서버 공개 상태 `reconstructionCompleted`로 새로고침 후 완료 상태 복원

## Accusation UX

- 서버 `canAccuse`를 그대로 사용
- 증거 수·점수·현재 챕터·재구성 완료 상태를 준비 상태로 표시
- 재구성 전 지목 가능 상태에는 추가 조사/재구성 안내를 표시하되 지목을 차단하지 않음
- 기존 지목 횟수, 확인 모달, 엔딩 판정은 변경하지 않음

## Regression

- Backend: **7136 passed / 226 skipped / 0 failed**
- Frontend TypeScript 및 production build: **PASS**
- Evidence/재구성 계약 검사: **PASS**
- Spoiler inspection: **PASS**
- `git diff --check`: **PASS**
- 정적·빌드 검사는 실제 브라우저 렌더링을 대체하지 않음

## Visual QA 제한

- synthetic mock server와 Vite 실행은 준비했으나 CUA 브라우저에서 localhost가 `ERR_CONNECTION_TIMED_OUT`으로 접근되지 않음
- 따라서 Desktop 1920×1080, Laptop 1366×768, Tablet 768×1024, Mobile 390×844의 실제 렌더링·overflow·키보드 조작은 **BLOCKED**
- private 운영 runtime을 사용한 실제 콘텐츠 플레이 및 운영 데이터 검증도 **BLOCKED**
- 실제 스크린샷은 생성하지 않음

## 보안·정책

- 실제 범인, 정답 조합, private manifest, 보호 원문·이미지, 운영 토큰·DB는 변경 파일과 보고서에 포함하지 않음
- 기존 챕터 해금, 증거 배점·획득 조건, 범인 판정, 재구성 원장, 엔딩, E26/E30 보호 정책은 변경하지 않음
- 운영 AWS에는 접근하거나 수정하지 않음

## 남은 작업

- private runtime에서 실제 E03~E06 획득 및 NPC 10명 대화 검증
- 네 viewport 실제 브라우저 캡처 및 키보드/overflow 점검
- 실제 FULL/DEEP 엔딩과 종료 세션 archive 검증
- 위 검증 전에는 PR/merge 준비 완료로 간주하지 않음
