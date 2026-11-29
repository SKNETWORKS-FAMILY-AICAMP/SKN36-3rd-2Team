# Day 8 - 운영 배포 준비 및 보안 검증

## 1. 개요

- 이슈: #185
- 콘텐츠: case001_1120
- 로컬 검증 릴리스: v0.15.0
- 배포 준비 상태: CONDITIONAL / NOT RELEASED

## 2. 검증 환경

| 구성 요소 | 버전 |
|---|---|
| Python | 3.13.15 |
| Docker | 29.6.2 |
| Docker Compose | 5.3.1 |
| uv | 0.12.2 |
| FastAPI | 0.162.2 |
| Uvicorn | 0.54.0 |
| Django | 5.2.19 |
| DRF | 3.16.1 |
| MCP | 2.3.0 |
| OpenAI SDK | 3.46.0 |
| Qdrant | 1.16.0 |
| Neo4j Server | 5.26.32 |
| Neo4j Driver | 6.4.1 |
| Ollama SDK | 0.6.3 |
| Pydantic | 2.14.2 |
| pytest | 9.2.0 |
| Gitleaks | 8.30.1 |

## 3. 운영 Health Check

| Endpoint | 역할 |
|---|---|
| GET /health/live | FastAPI 프로세스 응답 |
| GET /health/ready | 확장판 Runtime 초기화 상태 |
| GET /api/health/ | Django 프로세스 응답 |

Readiness는 초기화 완료 여부를 확인한다.
초기화 이후 발생한 모든 외부 서비스 장애를
실시간 감지하는 종합 의존성 검사와는 다르다.

Health Check는 게임 OpenAPI 명세와 분리하였다.
내부 경로, 인증 정보 및 정답 데이터를 반환하지 않는다.

## 4. 환경변수 정의

| 환경변수 | 역할 |
|---|---|
| LLM_PROVIDER | NPC LLM 공급자 |
| OPENAI_MODEL | NPC 생성 모델 |
| OPENAI_API_KEY | 외부 생성 서비스 인증 |
| OPENAI_TIMEOUT_SECONDS | OpenAI 요청 제한시간 |
| OLLAMA_BASE_URL | Ollama 접근 주소 |
| OLLAMA_MODEL | 로컬 생성 모델 |
| QDRANT_URL | Qdrant 접근 주소 |
| NEO4J_URI | Neo4j 연결 주소 |
| NEO4J_USER | Neo4j 사용자 |
| NEO4J_PASSWORD | Neo4j 인증 |
| CRIMESCENE_SESSION_SECRET | 게임 소유권 서명 |
| CRIMESCENE_COOKIE_SECURE | Secure Cookie 설정 |
| CRIMESCENE_CORS_ORIGINS | 허용 Origin 목록 |
| CRIMESCENE_EXPANDED_RELEASE_VERSION | 콘텐츠 릴리스 선택 |
| CRIMESCENE_EXPANDED_DB_PATH | 게임 SQLite 경로 |
| CRIMESCENE_REQUIRE_EXPANDED_TRUTH | 판정 원장 필수 여부 |
| CRIMESCENE_E30_CONSENT_REVIEW_VERSION | 보호 콘텐츠 검토 버전 |
| CRIMESCENE_ALLOW_LOCAL_TEST_SPEECH | 로컬 시험 대사 허용 |
| CRIMESCENE_ENABLE_SEMANTIC_DIALOGUE | 실험 대화 기능 |
| CRIMESCENE_ENABLE_SEMANTIC_FAST_PATH | 실험 빠른 응답 경로 |
| CRIMESCENE_ENABLE_PILOT_SPEECH | 시험 대사 기능 |
| DJANGO_SECRET_KEY | Django 비밀키 |
| DJANGO_DEBUG | Django Debug 여부 |
| DJANGO_ALLOWED_HOSTS | Django 허용 Host |
| DJANGO_CONTENT_SERVICE_TOKEN | Django 내부 API 인증 |

확장판 Django 주소는 현재 코드에서 127.0.0.1:18004로 고정된다.
일부 확장판 검색 구성 역시 로컬 서비스 주소를 전제로 한다.

레거시 DJANGO_CONTENT_BASE_URL 설정이
확장판의 모든 내부 연결 주소를 변경하지는 않는다.

실제 인증 정보는 저장소, 로그 및 프론트엔드에 포함하지 않는다.

## 5. CORS 및 Cookie

- HttpOnly 적용
- SameSite=Lax 적용
- 운영 HTTPS 환경에서 Secure=true 적용 필요
- 명시적 CORS Origin 목록 지원
- 와일드카드 Origin 거부
- 빈 Origin 설정으로 Cross-Origin 허용 비활성화
- 기존 개발 Origin 기본값 유지
- 운영 환경에서는 동일 Origin Reverse Proxy 권장

CORS는 브라우저 접근 정책이며
서버 자체의 인증 및 네트워크 접근 제어를 대체하지 않는다.

## 6. 검증 결과

| 항목 | 결과 |
|---|---|
| Health 및 CORS 테스트 | 18 PASS |
| 실제 HTTP 통합 검증 | 16/16 PASS |
| 전체 기본 회귀 | 3574 PASS |
| Failed | 0 |
| Skipped | 26 |
| 실행 시간 | 234.79초 |
| Backend Lock | PASS |
| Django Lock | PASS |
| Docker Compose 설정 | PASS |
| 민감 파일 Git Ignore | PASS |

외부 서비스 및 비공개 이미지 opt-in 25건은
직전 #183에서 통과하였다.
이번 변경 이후에는 재실행하지 않았다.

Windows 심볼릭 링크 테스트 1건은 미실행 상태이다.

## 7. Secret Scanning

Gitleaks v8.30.1을 읽기 전용 Docker 환경에서 실행하였다.

| 검사 | 결과 |
|---|---|
| Git 전체 이력 | 213 commits |
| 검사 용량 | 약 7.28 MB |
| 최초 탐지 | 2 |
| 확인된 테스트 Fixture 오탐 | 2 |
| 검사 당시 Staged 변경 | 0 |
| 실제 인증 정보 확인 | 0 |

탐지 위치:

- backend/tests/test_npc_persona.py:25
- backend/tests/test_npc_persona.py:26
- Commit: 2387ca6cbe7b79a6808a47ba9060634b8365769e
- Rule: generic-api-key

두 문자열은 NPC 비공개 정보가 프롬프트에
노출되지 않는지 확인하는 테스트용 데이터이다.

해당 커밋과 현재 dev 코드를 대조하여 오탐으로 분류하였다.
전역 탐지 규칙 비활성화 및 Git 이력 삭제는 수행하지 않았다.

검사 종료 코드 1은 원본 탐지 결과로 보존한다.
검사 범위 밖의 보안 취약점이 없다는 의미는 아니다.

## 8. 운영 배포 체크리스트

- [x] Docker Compose 설정 검증
- [x] Python 의존성 Lock 검증
- [x] 환경변수 예시 오류 수정
- [x] SQLite 및 비공개 파일 Git Ignore 수정
- [x] Health Check 구현
- [x] CORS 설정 구현
- [x] 실제 Uvicorn HTTP 검증
- [x] Cookie 기반 세션 접근 제어 검증
- [x] 기본 회귀 테스트 통과
- [x] Git 이력 탐지 분석
- [ ] 신규 환경 전체 복원 검증
- [ ] 실제 HTTPS Secure Cookie 검증
- [ ] 운영용 ASGI/WSGI 실행 구성
- [ ] 운영 로깅 및 모니터링 구성
- [ ] Linux 심볼릭 링크 보안 검증
- [ ] PostgreSQL 영속성 전환
- [ ] 실제 콘텐츠 운영 승인
- [ ] 실제 운영 환경 부하 테스트
- [ ] AWS 운영 배포

## 9. 배포 사양 검토

초기 소규모 통합 환경의 검토 출발점:

- CPU: 4 vCPU
- RAM: 16 GiB
- SSD: 80~100 GiB
- OS: Linux
- NPC 생성: 외부 OpenAI API
- 로컬 임베딩: Ollama BGE-M3

위 사양은 측정 기반 보장값이 아닌 초기 검토안이다.
Qdrant, Neo4j JVM, Ollama 동시 메모리 사용량을 측정해야 한다.

비용은 EC2, EBS, 공인 IPv4, 데이터 전송,
백업, 모니터링, OpenAI 토큰 및 향후 RDS를 구분하여 산정한다.

실제 AWS 리전 및 인스턴스 선택, 월 비용 산정은
배포 구성 확정 후 진행한다.

## 10. 결론

로컬 네트워크 기반 통합 검증 및 배포 준비 코드는 완료하였다.
실제 AWS 배포 및 정식 콘텐츠 공개는 아직 완료되지 않았다.
