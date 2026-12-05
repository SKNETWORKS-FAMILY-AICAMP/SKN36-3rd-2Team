# STEP 5 - NPC Long-Term Memory and Dialogue Policy

## 1. 개발 목표

- NPC별 전체 대화 기록 영구 저장
- Hybrid RAG와 SQLite 장기 메모리 통합
- 이전 NPC 발언 및 증거 문맥 복원
- 캐릭터별 거절 응답 다양화
- 사건 단위 질문 이해와 부분 답변 개선

## 2. 주요 구현 사항

### Persistence

- 전체 검증 대화 보존 옵션
- Atomic Commit 트랜잭션 유지
- 기존 최근 50턴 조회 API 유지
- 최초 대화와 관련 과거 대화 별도 조회
- 서버 재시작 후 대화 기록 복원

### Long-Term Memory

- 한국어 어휘 및 bigram 기반 검색
- 시각 정규화 및 불일치 사건 제외
- HMAC 서명이 검증된 NPC 발언 검색
- 최초 1턴, 최근 4턴, 관련 과거 최대 4턴 선택
- 생성 및 의미 검증 모델에 대화 문맥 전달

### Dialogue Policy

- NPC별 일반 거절 표현 30개 추가
- NPC별 원인 기반 응답 20개 추가
- 최근 사용한 거절 표현의 반복 방지
- 일정, 실제 만남, 대화 내용 구분
- 근거가 있는 부분 답변 허용
- 구체적인 재질문에 대한 증거 문맥 복원

### Security

- 세션 및 NPC별 기록 격리
- HMAC 서명 및 revision 검증
- 현재 승인 근거 재검증
- 미획득 및 미제시 증거 접근 제한
- 비공개 증거 보호
- 읽기 전용 증거 문맥 복원
- 필수 승인 진술 및 기존 접근 정책 유지

## 3. 테스트 결과

| Test | Passed | Failed | Skipped |
|---|---:|---:|---:|
| Related regression | 338 | 0 | 0 |
| Feature-enabled regression | 295 | 0 | 0 |
| HMAC and Atomic retention | 3 | 0 | 0 |
| Evidence context security | 9 | 0 | 0 |
| Full backend regression | 6086 | 0 | 27 |

- Full pytest duration: 255.91 seconds
- Total command duration: 259.03 seconds
- Exit code: 0
- Python: 3.13.15
- pytest: 9.2.0
- Test counts overlap and must not be summed.

## 4. Deployment Configuration

CRIMESCENE_ENABLE_NPC_LONG_TERM_MEMORY=true
CRIMESCENE_ENABLE_NPC_ADAPTIVE_REFUSAL=true
CRIMESCENE_ENABLE_NPC_FALLBACK=true

Existing staged NPC unlock and OpenAI quota settings remain unchanged.

## 5. Limitations and Operational Risks

- Long-term retrieval is lexical, not embedding-based semantic search.
- Archive scanning cost grows with conversation volume.
- Expanded prompts may increase token consumption.
- Previously deleted conversations cannot be recovered.
- Older application versions may resume pruning archived exchanges.
- Full regression was executed with optional feature flags disabled.
- Live OpenAI quality and AWS performance require separate evaluation.
- AWS deployment and runtime configuration are not yet completed.
