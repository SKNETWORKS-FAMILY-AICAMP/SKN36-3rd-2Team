# Day 12 실제 브라우저 통합 테스트 결과

- Issue: #274
- Project: 마지막 기록: 졸업하지 못한 밤
- Case: CASE-001
- Date: 2026-12-01
- Content Version: case001_1120
- Release Version: v0.15.0
- RAG Collection: case001_rag_1120_revision2
- Status: 1차 통합 검증 종료 / 수정 필요

## 1. 검증 목적

실제 React 프론트엔드와 FastAPI, Django 콘텐츠 서비스,
Qdrant, Neo4j, Ollama 및 OpenAI를 연결하여
확장판 게임의 기능과 사용성을 검증한다.

자동화 테스트 성공 여부와 실제 사용자 플레이 품질을
별도로 평가한다.

## 2. 검증 환경

| 구성 요소 | 실행 환경 |
|---|---|
| Frontend | React / Vite, 127.0.0.1:5173 |
| FastAPI | Expanded Runtime, 127.0.0.1:8000 |
| Django | 127.0.0.1:18004 |
| Qdrant | v1.16.0 |
| Neo4j | 5.26.32 |
| Embedding | Ollama bge-m3 |
| NPC LLM | OpenAI gpt-5.6-luna |
| Game State | 별도 로컬 SQLite 테스트 DB |

운영 DB 및 실제 배포 환경과 분리된 로컬 검증이다.

최신 프론트 작업 브랜치 전체가 병합된 상태는 아니다.

## 3. 자동화 및 HTTP 검증

| 검증 | 결과 |
|---|---|
| Investigation Regression | 41 passed |
| Day 9 Integration | 12 passed |
| 전체 pytest | 4,830 passed / 26 skipped |
| 실제 HTTP 통합 검증 | 64/64 assertions passed |
| E15 직접 획득 API | PASS |
| E24 직접 획득 API | PASS |
| Frontend Build | PASS |
| Frontend Spoiler Check | PASS |

64개 검증은 실제 HTTP 요청 기반 assertion 결과이며,
별도의 pytest 테스트 개수를 의미하지 않는다.

## 4. 현장 조사 브라우저 검증

| Chapter | Evidence | 획득 점수 | 결과 |
|---|---|---:|---|
| CH01 | E11 | 1 | PASS |
| CH01 | E19 | 1 | PASS |
| CH01 | E20 | 2 | PASS |
| CH02 | E12 | 1 | PASS |
| CH02 | E13 | 2 | PASS |
| CH02 | E14 | 3 | PASS |
| CH03 | E21 | 2 | PASS |
| CH03 | E23 | 3 | PASS |
| CH03 | E25 | 2 | PASS |

- 현장 증거 획득: 9/9
- 수집 점수: 17/65
- 점수 기준 수집률: 26.15%
- 중복 획득 방지: PASS
- 선행 조건 접근 제한: PASS

E21은 기존 프론트 안내데스크에서 획득되었다.
서버 기준 위치는 보안 통제실이므로 위치 불일치가 남아 있다.

E25는 E23 획득 전 접근이 제한되었으며,
E23 획득 이후 정상적으로 획득되었다.

챕터 이동은 개발자 도구에서 서버 API를 직접 호출하여 진행했다.
따라서 자연스러운 사용자 플레이 E2E 성공으로 평가하지 않는다.

## 5. NPC 및 RAG 검증

### 5.1 실제 AI 호출

| 항목 | 결과 |
|---|---|
| Ollama Embedding HTTP | 200 |
| Qdrant Query HTTP | 200 |
| OpenAI Completion HTTP | 200 |
| NPC 근거 검증 | 성공 |
| Chat HTTP | 200 |

관측된 LLM 호출 1건:

- Model: gpt-5.6-luna
- Wall time: 2.06 seconds
- Prompt tokens: 3290
- Output tokens: 84
- Verified sources: 2

단일 호출 측정값이며 평균 응답 시간이 아니다.

### 5.2 답변 품질

확인된 문제:

- NPC가 자연스러운 1인칭 대화 대신 자료 원문을 인용한다.
- NPC별 고정 도입 문구가 반복된다.
- 질문에 직접 답하지 않는 근거가 선택된다.
- 서로 다른 NPC가 동일한 회피 응답을 반환한다.
- 일부 수사 목표에 따라 질문해도 충분한 정보를 얻기 어렵다.

관련 코드:

- chat/npc_natural_reply.py
- retriever/npc_response_gate.py
- retriever/npc_output_guard.py
- chat/npc_semantic_router.py
- chat/npc_relevance_guard.py

현재 출력 계약은 검증된 원문 인용을 강제한다.

자연어 생성 개선 시 기존 정보 공개 정책과
스포일러 방지 기능은 유지해야 한다.

공통 Fallback의 정확한 발생 분기는
요청별 서버 로그를 추가 분석해야 한다.

## 6. 증거 획득 가능 목록

GET /api/games/{session_id}/evidence/available

실제 응답 상태: HTTP 503

기존 API는 acquisition_policy_ids 및
acquisition_evaluator를 요구한다.

확장판 초기화는 approved_acquisition_routes 및
published_npc_acquisition을 사용한다.

기존 API와 확장판 초기화 계약의 불일치가 확인되었다.

승인된 획득 경로를 재사용하는 방식으로 개선해야 하며,
임의 정책 삽입 또는 접근 제한 우회는 허용하지 않는다.

E15 및 E24 직접 조사 API는 정상 검증되었으나,
일반 UI를 통한 획득은 추가 검증이 필요하다.

## 7. 증거 제시 및 비교

| 기능 | 결과 |
|---|---|
| 단일 증거 제시 | PASS |
| 증거 2개 동시 선택 | PASS |
| 증거 2개 좌우 비교 | PASS |
| NPC에게 2개 동시 제시 | FAIL |
| note 전달 | 미검증 |
| 일부 증거 이름 표시 | FAIL |
| 증거 상세 기록 표시 | 추가 확인 필요 |

현재 프론트는 증거 1개 제시 제한을 표시한다.

복수 증거 요청 계약 및 상세 문서 응답은
백엔드와 프론트가 함께 재검증해야 한다.

## 8. 타임라인

GET /api/games/{session_id}/timeline

- 실제 HTTP: 404
- Frontend API 호출 구현: 확인
- Backend API 등록: 확인되지 않음
- FastAPI OpenAPI 경로: 없음

현재 런타임에 타임라인 API가 등록되어 있지 않다.

시간순 정렬, 발견순 정렬 및 모순 표시의
실제 데이터 검증은 API 구현 이후 진행한다.

## 9. 자금 공백 퍼즐

- GET 및 Submit API 등록 확인
- CH03 조회 시 HTTP 403
- 퍼즐 상세 정보 미노출 확인

403은 해당 상태에서 접근 제한이 동작했다는 근거이다.
정확한 거부 분기 및 CH02 정상 플레이는 미검증이다.

현재 승인 릴리스의 퍼즐 준비 상태가 충족되지 않아
정답 제출 및 정상 진행 검증을 보류한다.

## 10. 인물관계도

- NPC 10명 및 피해자 표시: PASS
- 인물 이름 및 상세 정보 표시: PASS
- 전체 관계 화면: PASS
- 공개 관계: 0건
- 일부 인물 카드 겹침: 개선 필요

Graph에 저장된 관계와 공개 승인된 관계는 구분한다.

공개 관계가 없다는 이유만으로
관계 공개 권한을 완화하지 않는다.

## 11. 수사 기록

- 추리 노트 화면: PASS
- NPC 진술 저장: PASS
- 진술 목록 표시: PASS
- 진술 2개 선택 및 대조 버튼 활성화: PASS
- 진술 대조 실행 결과: 미검증
- 추리 메모 저장 및 복원: 추가 검증 필요

진술 저장 버튼과 대조 활성화 조건이 직관적이지 않다.

기능의 존재 여부와 사용자 접근성을 별도로 평가한다.

## 12. 세션 복원

브라우저 탭 종료 후 재접속 결과:

- 기존 게임 자동 복원
- CH03 상태 유지
- 증거 9개 유지
- NPC 선택 및 대화 기록 유지
- 누적 점수 17/65 유지
- 남은 지목 기회 3회 유지

기존 세션과 신규 테스트 DB가 불일치할 경우
HTTP 404가 발생하는 사례도 확인했다.

동일 브라우저 재접속 검증이며,
서버 재시작 및 다른 기기 복원 검증은 아니다.

## 13. 최종 추리 접근 제한

최종 관측 상태:

| 항목 | 값 |
|---|---|
| Phase | INVESTIGATION |
| Chapter | CH03 |
| Score | 17 |
| Total | 65 |
| Collection Rate | 26.15% |
| Can Accuse | false |
| Attempts Left | 3 |
| Revision | 26 |

CH04 전환 요청:

- HTTP 409
- 챕터 진행 조건이 충족되지 않았습니다.

진입 제한 응답이 정상적으로 반환되었다.

구체적인 미충족 조건은 별도 분석이 필요하다.
실제 지목 요청 차단, 정답 판정, 오답 처리 및
5종 엔딩 성공 경로는 검증하지 않았다.

## 14. 종합 판정

| 영역 | 결과 |
|---|---|
| 인프라 및 AI 연결 | PASS |
| 현장 증거 획득 | 9/9 PASS |
| 챕터 전환 API | PASS |
| 챕터 전환 UI | FAIL |
| NPC Chat API | PASS |
| NPC 답변 품질 | FAIL |
| Evidence Available API | FAIL |
| 복수 증거 제시 UI | FAIL |
| 증거 비교 | PARTIAL |
| 타임라인 API | FAIL |
| 인물관계도 | PARTIAL |
| 추리 노트 | PARTIAL |
| 동일 브라우저 세션 복원 | PASS |
| 최종 추리 접근 제한 | PASS |
| 퍼즐 정상 플레이 | BLOCKED |
| 최종 추리 및 엔딩 | BLOCKED |

## 15. 후속 조치

- 백엔드 및 프론트엔드 개선 백로그 관리
- 최신 프론트 브랜치 병합 이후 재검증
- AWS Staging 환경 구축 검토
- 실제 승인 콘텐츠 기반 최종 플레이 테스트
- 회귀 테스트 및 정보 공개 보안 검증

현재 결과는 로컬 통합 테스트 결과이며,
정식 출시 승인 또는 전체 게임 E2E 성공을 의미하지 않는다.
