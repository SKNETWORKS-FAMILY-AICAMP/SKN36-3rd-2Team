# Day 8 - 백엔드 최종 인수인계

## 1. 현재 기준

- 기준 브랜치: dev
- 콘텐츠 버전: case001_1120
- 로컬 검증 릴리스: v0.15.0
- RAG: case001_rag_1120_revision2
- 기본 회귀: 3574 passed, 26 skipped
- 직전 외부 서비스 포함 회귀: 3581 passed, 1 skipped

개발 완료 목표: 2026-12-02
최종 발표: 2026-12-04

## 2. 완료 범위

- 백엔드 기능 개발 및 회귀 검증
- Multi-Agent 및 MCP 통합
- RAG 및 실제 OpenAI 생성 검증
- FastAPI 및 Django HTTP 연동
- 운영 Health Check
- CORS 구성
- OpenAPI 및 연동 계약
- Secret Scanning 및 오탐 분석
- 배포 재현 절차 문서화

## 3. P0 잔여 작업

| 작업 | 관련 이슈 |
|---|---|
| 복수 증거 제시 및 note 실제 구현 | #215 |
| 발견 기반 타임라인 API | #216 |
| 실제 퍼즐 정본 승인 | #182 |
| 최종 판정 원장 승인 및 활성화 | #230 |
| E30 획득 및 심화 엔딩 | #195 |
| 실제 정본 기반 전체 자연 플레이 | #217 |
| PostgreSQL 전환 | 별도 이슈 |
| 실제 프론트 브라우저 통합 | 별도 검증 |
| AWS 운영 배포 | 별도 배포 작업 |

P0 우선순위는 현재 마감 일정에 맞춘 제안이다.
스토리 승인 및 팀 합의에 따라 조정한다.

## 4. 배포 필수 조건

1. 운영 콘텐츠 승인
2. 릴리스 및 RAG 정합성
3. 최종 판정 원장 검증
4. 운영 DB 영속성 및 백업
5. 내부 서비스 네트워크 격리
6. HTTPS 및 Secure Cookie
7. 운영 Secret 공급
8. 프론트엔드 실제 통합
9. 전체 회귀 및 외부 서비스 검증
10. 운영 장애 대응 및 Rollback

현재 릴리스는 로컬 통합 테스트 전용이다.

## 5. 운영 제한

- SQLite 기반 영속성
- 일부 내부 서비스 주소의 로컬 고정
- PostgreSQL 미전환
- 운영용 Reverse Proxy 및 배포 구성 미완료
- 신규 환경 복원 테스트 미완료
- 공개 Graph Edge 0개
- 실제 퍼즐 및 판정 원장 승인 대기
- E30 검토 계약 미설정
- Linux 심볼릭 링크 검증 필요

## 6. 프론트 전달 사항

- 게임 OpenAPI: docs/day8/openapi.json
- 최신 계약: docs/day8/07-final-api-contract.md
- 퍼즐 requiredEvidenceIds 지원
- 현재 복수 증거 제시는 비활성화 유지
- 타임라인 실제 API 구현 대기
- 미승인 콘텐츠 HTTP 503 처리
- Revision 충돌 및 세션 복원 처리

## 7. 개발 및 배포 문서

- [배포 준비 및 보안](08-deployment-readiness.md)
- [Runtime 재현](09-runtime-reproduction.md)
- [백엔드 아키텍처](10-final-backend-architecture.md)
- [개발 종합 보고서](11-final-development-report.md)
- [최종 API 계약](07-final-api-contract.md)
- [기존 Day10 인수인계](../day9/13-day10-handover.md)

## 8. 보안 주의사항

실제 게임 정답, 스토리 원본, 서비스 인증 정보,
로컬 게임 DB, 운영 콘텐츠 및 평가 로그는
공개 저장소에 포함하지 않는다.

정식 승인 없이 콘텐츠 공개 조건을 완화하지 않는다.

## 9. 최종 상태

Day8 계획에 따른 배포 준비 및 문서화를 완료 대상으로 한다.

실제 AWS 배포 및 최종 정식 출시 완료는
후속 통합 작업에서 별도 판정한다.
