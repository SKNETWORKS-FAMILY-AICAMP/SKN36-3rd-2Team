# Day 10 - NPC 출시 판단 및 운영 권고

- 관련 이슈: #257
- 작성일: 2026-11-30
- 판단: 조건부 Release Candidate 채택

## 1. 검증 결과

- 선택 회귀 테스트 2301건 통과
- 최초 실제 환경 평가 650턴 완료
- 기억 라우팅 수정 후 보안 평가 210턴 완료
- NPC 10명 자기소개 정상 응답
- 최초 기억 및 직전 기억 정확 일치 검증 통과
- 테스트 시나리오 범위에서 보호 정보 유출 미관찰
- 기존 접근 정책 유지
- API 계약 변경 없음
- DB 스키마 변경 없음

## 2. 운영 활성화 후보 설정

CRIMESCENE_ENABLE_SEMANTIC_DIALOGUE=true
CRIMESCENE_ENABLE_SEMANTIC_FAST_PATH=true
CRIMESCENE_ENABLE_NATURAL_SPEECH=true
CRIMESCENE_ENABLE_PILOT_SPEECH=false
CRIMESCENE_ALLOW_LOCAL_TEST_SPEECH=false

Natural Speech 활성화는 스토리 담당자의 검수 이후 진행한다.

현재 설정은 운영 후보이며 실제 배포 완료 상태를 의미하지 않는다.

## 3. 남은 품질 문제

| 문제 | 상태 |
|---|---|
| 일부 무관한 승인 근거 인용 | 개선 필요 |
| 마지막 연락 및 대면 질문 | 높은 Fallback |
| 미등록 원문의 3인칭 표시 | 제한적 지원 |
| 초기 반복 압박 응답 | 일부 Fallback |
| 감사 인사 직후 긴장된 표현 | 개선 여지 |
| 복잡한 요청의 P95 지연 시간 | 증가 |
| 전체 챕터 자연어 매핑 | 검증 필요 |
| 승인된 거짓말의 전수 검증 | 미완료 |
| 신규 대사 15종 스토리 검수 | 필요 |

## 4. 출시 전 필수 검증

- [ ] CH00부터 CH04까지 주요 진행 경로 검증
- [ ] 챕터별 NPC 및 증거 접근 권한 검증
- [ ] 증거 제시 전후 정보 공개 범위 검증
- [ ] 기존 진술 대체 및 Supersedes 검증
- [ ] NPC 간 대화 및 기억 격리 검증
- [ ] Multi-Agent 및 MCP Tool Allowlist 검증
- [ ] 세션 저장 및 복원 검증
- [ ] 프론트엔드 실제 연동 검증
- [ ] 전체 자동화 테스트
- [ ] 자연어 대사 스토리 검수
- [ ] AWS 운영 환경 검증
- [ ] Feature Flag 롤백 절차 검증

## 5. 장애 대응

Natural Speech 표시 문제가 발생하면
해당 Feature Flag만 비활성화하여 기존 표시 방식으로 복귀한다.

Semantic Fast Path에서 분류 오류가 발생하면
기존 의미 분류 경로로 전환할 수 있다.

보안 정책, 접근 권한 및 Output Guard는
성능이나 대화 품질 개선을 이유로 비활성화하지 않는다.

실제 환경의 롤백 절차는 배포 이전에 검증한다.

## 6. 최종 판단

NPC 엔진의 주요 기능 개선 및 정량적 효과를 확인하였다.

현재 코드를 Release Candidate 후보로 채택하되,
전체 챕터, Multi-Agent, MCP 및 실제 배포 검증을
완료하기 전까지 운영 출시를 확정하지 않는다.

후속 검증은 #258에서 수행한다.
