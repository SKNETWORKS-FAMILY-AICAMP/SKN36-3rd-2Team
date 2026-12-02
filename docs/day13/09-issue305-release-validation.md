# Issue #305 - Public Release Validation

## 1. 작업 개요

- 프로젝트: 마지막 기록 - 졸업하지 못한 밤
- Case: CASE-001
- 작업 일자: 2026-12-02
- 작업 브랜치: feature/305-public-release
- 대상 브랜치: dev
- 작업 범위: 게임 진행 고도화, 보호 콘텐츠, 보안 및 릴리스 검증

## 2. 주요 구현 사항

### 2.1 복수 증거 제시

- 최대 2개 증거 동시 제시 지원
- 기존 단일 증거 요청 하위 호환성 유지
- Agent 및 Orchestrator 증거 전달 계약 확장
- NPC 반응 및 증거 제시 권한 검증
- 프론트엔드 복수 증거 API 요청 연동

### 2.2 최종 추리 고도화

- 동기, 접근, 타임라인, 은폐의 4개 추리 축
- 서버 기반 추리 조건 평가
- Expanded Truth Runtime 검증 강화
- 기존 엔딩 판정 정책 유지

### 2.3 E30 보호 콘텐츠

- 서버 기반 NPC 접촉 조건 검증
- 플레이어 명시적 동의
- Django 독립 승인 계약
- 기본 릴리스 및 검토 버전 검증
- 승인 콘텐츠 SHA-256 무결성 검증
- 보호 증거 획득 및 3점 지급
- 승인된 서면 진술 상세 조회
- 일반 RAG 공개 경로와 보호 원문 조회 경로 분리

### 2.4 보안 및 동시성

- 세션 소유권 검증
- Revision 기반 낙관적 동시성 제어
- SQLite 트랜잭션 내부 NPC 선택 검증
- 중복 증거 획득 방지
- 스토리 이벤트 검증 실패 시 상태 저장 차단
- Django 서비스 토큰 인증
- 콘텐츠 승인 실패 시 Fail-closed
- 승인 버전 변경 시 과거 플레이어 동의 무효화
- 보호 콘텐츠 응답 private, no-store 적용
- 기존 STORY_030 일반 전달 차단 유지

## 3. 테스트 결과

| Test Suite | Passed | Failed | Skipped |
|---|---:|---:|---:|
| FastAPI Full Regression | 5038 | 0 | 26 |
| Django Full Regression | 261 | 0 | 0 |
| Total | 5299 | 0 | 26 |

실행된 전체 테스트 성공률: 100%

전체 수집 테스트 대비 통과율: 99.51%

부분 테스트 결과는 전체 테스트에 포함되므로 중복 합산하지 않는다.

### 3.1 신규 통합 검증

- E30 HTTP 생명주기
- NPC 선택 동시성 충돌
- 스토리 이벤트 실패 시 상태 보존
- 콘텐츠 제공자 장애
- 다른 세션의 보호 콘텐츠 접근 차단
- 승인 검토 버전 변경
- 기존 미바인딩 동의 차단
- Django 실제 테스트 DB 기반 승인 및 HTTP 인증
- 승인 콘텐츠 변경 감지

### 3.2 Skipped Tests

| Reason | Count |
|---|---:|
| External Service Integration | 14 |
| Neo4j Integration | 6 |
| Ollama Integration | 3 |
| Private Ending Image Integration | 2 |
| Windows Symbolic Link | 1 |
| Total | 26 |

실제 외부 서비스 연동 검증은 스테이징 환경에서 추가 수행한다.

## 4. 프론트엔드 검증

| Item | Result |
|---|---|
| TypeScript Compilation | PASS |
| Vite Production Build | PASS |
| Spoiler Check | PASS |
| Transformed Modules | 2050 |
| Build Duration | 3.25 seconds |
| JavaScript Bundle | 466.74 KB |
| JavaScript Gzip | 161.88 KB |

복수 증거, 동의, 증거 획득 및 상세 조회 API 연결을 확인했다.

실제 UI 동작, 별도 note 전달 및 엔딩 응답 매핑은
스테이징 플레이 테스트에서 추가 검증한다.

## 5. 데이터베이스 검증

- Django System Check: PASS
- Django Migration Check: PASS
- 추가 Django Migration 없음
- GameState 신규 필드는 기본값을 통해 기존 세션과 호환

## 6. 보호 콘텐츠 운영 정책

E30 실제 공개는 다음 조건의 검증이 필요하다.

- 승인된 기본 콘텐츠 릴리스
- 독립적인 동의 검토 릴리스
- 독립적인 당사자 승인 릴리스
- 승인된 콘텐츠 원문의 무결성
- 플레이어 세션별 명시적 동의
- 서버 기반 진행 조건 충족

보호 콘텐츠 승인 환경변수:

- CRIMESCENE_E30_CONSENT_REVIEW_VERSION
- CRIMESCENE_E30_SUBJECT_REVIEW_VERSION

검증되지 않은 승인 레코드를 생성하거나
운영 환경에서 임의로 활성화하지 않는다.

## 7. 제한 사항 및 후속 작업

- 실제 운영 승인 레코드 미등록
- 스토리상 당사자 동의 및 안전 판정 추가 검증 필요
- STORY_030 전용 전달 경로 미구현
- 일반 STORY_030 전달 차단 유지
- 승인 변경 이후 기존 획득 세션 복구 정책 미구현
- 실제 FastAPI-Django 외부 서비스 연동 검증 필요
- 프론트엔드 전체 플레이 E2E 검증 필요
- 별도 note 필드의 실제 프론트엔드 전달 확인 필요
- 운영 환경에서 보호 콘텐츠 및 엔딩 접근 정책 추가 검증 필요

## 8. Release Decision

| Category | Decision |
|---|---|
| Backend Regression | PASS |
| Django Regression | PASS |
| Frontend Build | PASS |
| Spoiler Check | PASS |
| Migration Check | PASS |
| Staging Deployment | CONDITIONAL |
| Protected Content Activation | HOLD |
| Public Production Release | PENDING |

## 9. 배포 이후 검증 계획

1. Django 및 FastAPI 서비스 상태 확인
2. 프론트엔드 접속 및 신규 게임 생성
3. NPC 대화 및 복수 증거 제시
4. 증거 획득 및 중복 방지
5. 챕터 진행 및 세션 복원
6. 추리 및 일반 엔딩 검증
7. 미승인 보호 콘텐츠 접근 차단
8. 별도 승인된 환경에서 보호 증거 및 DEEP 엔딩 검증
9. 외부 서비스 연동 및 로그 확인

## 10. 결론

Issue #305의 핵심 기능 및 로컬 자동화 검증을 완료했다.

백엔드 테스트 5299개가 통과했으며 실패는 없었다.
프론트엔드 빌드 및 스포일러 검사도 통과했다.

실제 보호 콘텐츠 활성화와 정식 공개는 별도 승인 및
스테이징 검증을 완료한 이후 결정한다.
