# v0.17.0 Release Validation

- Date: 2026-12-03
- Status: LOCAL REGRESSION PASSED
- AWS Deployment: NOT PERFORMED
- Staging Authorization: PENDING

## 1. 최종 테스트 결과

| 항목 | 결과 |
|---|---:|
| 집중 회귀 | 634 passed |
| 전체 회귀 | 5571 passed |
| 실패 | 0 |
| 스킵 | 27 |
| 전체 | 5598 |
| 전체 회귀 시간 | 166.70초 |
| 실제 LLM 평가 | 165턴 |

## 2. 스킵 사유

| 사유 | 건수 |
|---|---:|
| 격리된 live 서비스 통합 환경 필요 | 14 |
| 심볼릭 링크 생성 불가 | 2 |
| 비공개 이미지 opt-in | 2 |
| 별도 Neo4j 통합 서버 미설정 | 6 |
| Ollama 통합 테스트 opt-in | 3 |

스킵된 테스트는 성공으로 집계하지 않는다.

## 3. 로컬 격리 릴리즈 검증

- 실제 Django 승인 API: PASS
- 승인 NPC 콘텐츠 72개: PASS
- 기존 릴리즈 접근 범위 유지: PASS
- 인증 없는 내부 API 차단: PASS
- 기존 DB 및 ZIP 보존: PASS
- 퍼즐 및 정답 원장 버전 결합: PASS
- 챕터 체크섬 등록: PASS
- 전체 코드 회귀 테스트: PASS

## 4. 릴리즈 무결성

- Manifest SHA256: `0cfca7b257f5ce433a08bcaf36760338d281361ca6aec84e7ba2f1d5a02896ed`
- Package SHA256: `6169070f4ffaff0d893593a45e675de841a2d4d26369622e745acda11ef5cc76`


## 5. 배포 전 필수 조건

1. 신규 콘텐츠 기획 승인 확정.
2. dev 병합 및 CI 검증.
3. 기존 AWS 릴리즈 및 Django DB 백업.
4. 스테이징 승인 레코드와 버전 바인딩 검증.
5. v0.17.0 Private Package 및 Django 승인 적용.
6. 생성형 NPC 및 Semantic Feature Flags 확인.
7. 기존 RAG revision2 호환성 확인.
8. 실제 HTTP API 및 CloudFront 플레이 검증.
9. 이전 릴리즈 복구 가능 여부 확인.

Private ZIP, 콘텐츠 DB, 토큰, API Key,
실제 대화 평가 원본은 Git 커밋에서 제외한다.

## 6. 기술적 한계

- C07 특정 일상 질문의 검증 실패가 반복됐다.
- 일부 일반 질문은 근거 부족 또는 검증으로 거절된다.
- 후속 질문에서 동일 표현이 반복될 수 있다.
- 추가 생성과 검증으로 응답 지연이 증가했다.
- 전체 실환경 통합 테스트는 별도로 필요하다.
- 스테이징 콘텐츠 승인 및 AWS 배포는 미완료이다.

## 7. 최종 판정

로컬 코드 회귀 검증은 통과했다.
실서비스 배포는 별도의 승인 및 검증이 필요하다.
