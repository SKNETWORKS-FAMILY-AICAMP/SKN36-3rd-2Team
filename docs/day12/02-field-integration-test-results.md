# Day12 - 현장 조사 통합 테스트 결과

## 1. 검증 개요

- 작성일: 2026-12-01
- 사건: CASE-001
- 콘텐츠 버전: case001_1120
- 검증 릴리스: v0.15.0
- 관련 이슈: #273, #274

기존 Mock 기반 회귀 테스트와 실제 로컬 서버를 이용한
HTTP 통합 테스트를 구분하여 기록한다.

## 2. 테스트 환경

| Component | Version / Configuration |
|---|---|
| Python | 3.13.15 |
| Django | 5.2.19 |
| FastAPI | Expanded application |
| pytest | 9.2.0 |
| Django Content Service | 127.0.0.1:18004 |
| FastAPI | 127.0.0.1:8000 |
| Qdrant | 127.0.0.1:6333 |
| Neo4j | 127.0.0.1:7687 |
| Ollama | 127.0.0.1:11434 |
| Content release | v0.15.0 |
| Game state DB | issue274_integration.sqlite3 |

실제 서버 검증에는 기존 승인 콘텐츠 DB를 사용하였다.

게임 상태는 별도의 통합 테스트 DB에 저장하였다.

## 3. 자동화 회귀 테스트

| Test Scope | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Investigation HTTP | 41 | 0 | 0 |
| Day9 investigation progression | 12 | 0 | 0 |
| Full backend suite | 4830 | 0 | 26 |

전체 백엔드 테스트 실행 시간:

164.45 seconds

신규 현장 조사 회귀 테스트 9개를 추가하였다.

위 테스트 수는 실행 범위가 중복되므로 서로 합산하지 않는다.

## 4. 실제 콘텐츠 릴리스 검증

| 항목 | 결과 |
|---|---|
| Django Health Check | PASS |
| FastAPI Liveness | PASS |
| FastAPI Readiness | PASS |
| Service token authentication | PASS |
| Release Manifest integrity | PASS |
| Content version | case001_1120 |
| Approved evidence | 28 |
| Approved investigation actions | 22 |
| Public field actions | 9 |
| Expanded truth approval | Not approved |
| Fund gap puzzle approval | Not approved |

승인된 Action 22개와 장소 API에서 공개하는
현장 조사 Action 9개는 서로 다른 검증 범위이다.

## 5. 실제 HTTP 통합 테스트

테스트 절차:

1. 새로운 게임 세션 생성
2. 프롤로그 완료
3. CH01 진입
4. 장소 및 Action 매핑 검증
5. 챕터 접근 제한 검증
6. CH01 증거 획득
7. CH03 진입
8. E21, E23, E25 획득
9. 중복 획득 및 Revision 충돌 검증
10. CH02 진입
11. E12, E13, E14 획득
12. 최종 점수 및 상태 확인
13. 별도 HTTP Client를 통한 세션 재접속

## 6. 장소 및 Action 검증

| 검증 항목 | 결과 |
|---|---|
| 주요 장소 7개 | PASS |
| 세부 공간 5개 | PASS |
| 장소별 정확한 Action 매핑 | PASS |
| 공개 Action 9개 고유성 | PASS |
| E21 보안 통제실 매핑 | PASS |
| E21 및 E25 독립 활성화 | PASS |

## 7. 실제 증거 획득 결과

| Chapter | Evidence | Expected | Actual | Result |
|---|---|---:|---:|---|
| CH01 | E11 | 1 | 1 | PASS |
| CH01 | E19 | 1 | 1 | PASS |
| CH01 | E20 | 2 | 2 | PASS |
| CH03 | E21 | 2 | 2 | PASS |
| CH03 | E23 | 3 | 3 | PASS |
| CH03 | E25 | 2 | 2 | PASS |
| CH02 | E12 | 1 | 1 | PASS |
| CH02 | E13 | 2 | 2 | PASS |
| CH02 | E14 | 3 | 3 | PASS |
| Total | 9 evidence | 17 | 17 | PASS |

Expected score는 승인 Release Manifest에서 읽어 검증하였다.

## 8. 접근 제어 및 상태 검증

| Test | Result |
|---|---|
| E21 CH03 이전 접근 차단 | PASS |
| E20 선행 조건 제한 | PASS |
| E25 E23 획득 이전 차단 | PASS |
| E21 중복 획득 방지 | PASS |
| E25 중복 획득 방지 | PASS |
| 이전 Revision 요청 거부 | PASS |
| 정상 획득 시 점수 반영 | PASS |
| 정상 획득 시 Revision 증가 | PASS |
| 게임 상태 재조회 | PASS |
| 별도 Client 세션 재접속 | PASS |

## 9. 최종 테스트 로그

~~~text
LIVE INVESTIGATION INTEGRATION: PASS
CHECKS PASSED: 64
EVIDENCE ACQUIRED: 9
FINAL CHAPTER: CH02
FINAL SCORE: 17
FINAL REVISION: 13
~~~

64건은 HTTP 통합 검증 스크립트의 성공한
검증 단언문 수이다.

pytest 테스트 케이스 64개를 의미하지 않는다.

## 10. 검증 과정에서 발견된 테스트 오류

최초 실서버 검증에서 E12의 점수 검증이 실패하였다.

원인:

- E12 기대값을 2점으로 잘못 지정
- E14 기대값을 2점으로 잘못 지정

실제 승인 점수:

- E12: 1점
- E14: 3점

검증 스크립트의 기대값을 승인 Manifest 기반으로 변경하였다.

재검증 결과 모든 증거의 실제 점수가 승인 점수와 일치하였다.

백엔드 운영 코드 및 콘텐츠 점수 수정은 수행하지 않았다.

## 11. 검증 범위 및 제한 사항

완료:

- Mock 기반 백엔드 회귀 테스트
- 실제 Django 승인 콘텐츠 조회
- 실제 FastAPI HTTP 요청
- 9개 현장 조사 증거 획득
- 점수 및 Revision 검증
- 동일 세션 재접속 및 저장 상태 확인

미완료:

- 프론트엔드 브라우저 통합 테스트
- E15 및 E24 기존 획득 경로 검증
- 프론트엔드 Build 및 Spoiler 최종 검사
- 서버 프로세스 재시작 이후 세션 복원 검증
- 미승인 최종 정답 원장 기반 엔딩 검증
- 미승인 자금 공백 퍼즐 검증

## 12. 최종 판정

Backend Field Investigation: PASS

Frontend Integration: PENDING

Full Product Release: NOT VERIFIED

현장 조사 백엔드의 변경 및 회귀 테스트를 통과하였다.

본 결과를 전체 게임 기능 또는 정식 배포 준비 완료의
근거로 확대 해석하지 않는다.

## 최종 통합 검증 결과 (2026-12-01)

- 전체 pytest: 4,830 passed, 26 skipped.
- 실제 HTTP assertion: 64/64 PASS.
- E15/E24 직접 HTTP 획득: PASS.
- Frontend Build 및 Spoiler 검사: PASS.
- 브라우저 현장 증거 획득: 9/9 PASS.
- 누적 수집 점수: 17/65.
- 동일 브라우저 세션 복원: PASS.
- NPC 답변 품질 및 챕터 전환 UI: FAIL.
- Evidence Available API: HTTP 503.
- Timeline API: HTTP 404.
- 복수 증거 제시 UI: 미연동.
- 최종 추리 및 엔딩: 검증 보류.

이 절은 이전 검증 예정 상태를 갱신한다.

챕터 이동은 직접 API 호출을 사용했으므로
전체 자연 플레이 E2E 성공을 의미하지 않는다.

상세 결과: [브라우저 통합 테스트](04-browser-integration-results.md)
