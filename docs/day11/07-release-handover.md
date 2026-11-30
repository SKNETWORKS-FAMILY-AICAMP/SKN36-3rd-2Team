# Release Candidate 인수인계 및 운영 가이드

- Issue: #259
- 기준 커밋: 0b28ec1
- Content: case001_1120
- 검증 Release: v0.15.0
- 상태: 조건부 Release Candidate

## 1. 실행 구성

| 서비스 | 로컬 검증 포트 |
|---|---:|
| Frontend | 5173 |
| FastAPI | 8000 |
| Django Content Service | 18004 |
| Qdrant | 6333 |
| Neo4j Bolt | 7687 |
| Neo4j HTTP | 7474 |
| Ollama | 11434 |

위 포트는 로컬 구성 기준이다.
AWS 운영 네트워크 구성과 동일하다고 가정하지 않는다.

## 2. 실행 전 필수 확인

- FastAPI 및 Django 독립 가상환경 준비.
- Qdrant, Neo4j 및 Ollama 연결 확인.
- BGE-M3 임베딩 모델 설치 확인.
- 승인된 Django 릴리스 확인.
- RAG 데이터셋과 승인 manifest 버전 일치 확인.
- 서비스 토큰 및 세션 비밀키 준비.
- 실제 콘텐츠 승인 및 배포 대상 파일 검수.

## 3. 확장판 진입점

레거시 진입점:

crimescene.api.main:app

확장판 진입점:

crimescene.api.expanded_main:app

두 런타임을 혼용하지 않는다.

확장판 소스의 기본 릴리스 버전은 v0.11.0이다.
v0.15.0 검증 환경에서는 명시적으로 버전을 지정한다.

## 4. 필수 서버 전용 데이터

| 경로 | 역할 |
|---|---|
| .local/case001_1120_runtime/catalog.draft.json | 콘텐츠 카탈로그 |
| .local/case001_1120_rag | 검증 RAG 데이터 |
| .local/case001_1120_source/content/case001 | 시나리오 원본 |
| .local/case001_1120_release/service-token.txt | 서비스 인증 |
| .local/case001_1120_release/expanded_case_truth.json | 서버 전용 정답 |
| .local/case001_1120_release/fund_gap_puzzle.json | 퍼즐 원본 |

해당 파일을 프론트 정적 경로에 배치하지 않는다.
실제 보호 콘텐츠 및 인증 정보는 Git에 포함하지 않는다.

## 5. 로컬 실행 예시

기존 승인된 Django 18004 서비스가 실행 중이어야 한다.

### 외부 서비스 확인

```powershell
docker ps
ollama list

foreach ($port in @(6333, 7687, 11434, 18004)) {
    [PSCustomObject]@{
        Port = $port
        Listening = Test-NetConnection `
            -ComputerName 127.0.0.1 `
            -Port $port `
            -InformationLevel Quiet `
            -WarningAction SilentlyContinue
    }
}
```

포트가 열려 있다는 사실만으로
서비스의 기능 정상 여부가 보장되지는 않는다.

### FastAPI 확장판

프로젝트 루트에서 실행한다.

```powershell
$env:CRIMESCENE_EXPANDED_RELEASE_VERSION = "v0.15.0"

$env:CRIMESCENE_EXPANDED_DB_PATH = (
    Join-Path (Get-Location).Path `
        ".local/case001_1120_release/manual_test.sqlite3"
)

$env:CRIMESCENE_COOKIE_SECURE = "false"
$env:CRIMESCENE_CORS_ORIGINS = "http://127.0.0.1:5173"

Push-Location backend

try {
    python -m uvicorn crimescene.api.expanded_main:app `
        --host 127.0.0.1 --port 8000
}
finally {
    Pop-Location
}
```

새 PowerShell 세션에서 실행한다.
백엔드 가상환경이 활성화되어 있어야 한다.
기존 운영 게임 DB를 재사용하지 않는다.

CRIMESCENE_SESSION_SECRET과 모델 Provider 설정은
기존 승인된 서버 환경 또는 비공개 설정에서 읽는다.

COOKIE_SECURE=false는 HTTP 로컬 테스트에만 사용한다.

확장판 시작 로그에서 다음 항목을 확인한다.

- RELEASE RUNTIME READY
- EXPANDED APPLICATION READY
- CONTENT VERSION: case001_1120
- RELEASE VERSION: v0.15.0

E30 승인 및 정답 로딩 상태는 별도로 확인한다.

### Frontend

별도의 PowerShell에서 실행한다.

```powershell
Set-Location frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

브라우저: http://127.0.0.1:5173

Frontend API 연결 설정은 현재 dev 브랜치의
실제 환경 설정과 일치하는지 확인한다.

## 6. Feature Flag

| 환경변수 | 후보 값 |
|---|---|
| CRIMESCENE_ENABLE_SEMANTIC_DIALOGUE | true |
| CRIMESCENE_ENABLE_SEMANTIC_FAST_PATH | true |
| CRIMESCENE_ENABLE_NATURAL_SPEECH | true |
| CRIMESCENE_ENABLE_PILOT_SPEECH | false |
| CRIMESCENE_ALLOW_LOCAL_TEST_SPEECH | false |

위 설정은 검증한 운영 후보이다.
자연어 대사 검수 이전에 운영 활성화를 확정하지 않는다.

대사 15종에 대한 스토리 검수 이후
Natural Speech 활성화 여부를 결정한다.

## 7. 콘텐츠 릴리스 점검

- 30개 증거 규칙과 승인 문서의 차이를 확인한다.
- 현재 확인된 승인 증거는 28개이다.
- 승인되지 않은 콘텐츠를 임의 공개하지 않는다.
- 공개 그래프 관계가 0개인 상태를 구분한다.
- E30은 별도 승인 및 플레이어 동의 정책을 유지한다.
- E30 승인 버전 환경변수는 실제 승인값만 사용한다.
- 정답 파일 및 퍼즐 파일의 무결성을 확인한다.
- 필요한 정답 구성이 없으면 엔딩 검증을 완료 처리하지 않는다.

관련 환경변수:

- CRIMESCENE_E30_CONSENT_REVIEW_VERSION
- CRIMESCENE_REQUIRE_EXPANDED_TRUTH

실제 승인 버전과 출시 조건에 따라 설정한다.

## 8. 실제 사이트 검증

- [ ] 오프닝 및 새 게임 생성.
- [ ] 장소 조사 및 증거 해금.
- [ ] NPC 10명 대화 및 접근 정책.
- [ ] 최초 및 직전 대화 기억.
- [ ] 반복 압박 및 일상 대화.
- [ ] 증거 1개 및 2개 제시.
- [ ] CH00~CH04 진행.
- [ ] 타임라인 및 자금 공백 퍼즐.
- [ ] 스토리 이벤트 및 목표 갱신.
- [ ] Hint / Deduction / Assist.
- [ ] 새로고침 및 세션 복원.
- [ ] E30 열람 동의.
- [ ] 최종 재구성 및 지목.
- [ ] 엔딩 5종 및 비공개 이미지.
- [ ] 비정상 요청 및 동시 Revision 충돌.
- [ ] 보호 정보 요청 및 타인 세션 접근.

테스트 과정의 서버 응답 코드와 재현 절차를 기록한다.
미승인 콘텐츠에 의한 정상 차단과 소프트웨어 결함을 구분한다.

## 9. 장애 대응 및 롤백

| 상황 | 대응 |
|---|---|
| 자연어 표시 문제 | Natural Speech 비활성화 검토 |
| Fast Path 오분류 | Fast Path 비활성화 검토 |
| 의미 분류 장애 | Semantic Dialogue 비활성화 검토 |
| RAG 불일치 | 승인 버전 및 데이터셋 검증 |
| Django 승인 실패 | Fail-closed 유지 및 서비스 복구 |
| Revision 충돌 | 최신 GameState 재조회 |
| 미승인 증거 | 기존 승인 정책 유지 |

Feature Flag 변경 후 관련 서비스를 재시작하고
회귀 테스트와 실제 사이트를 다시 검증한다.

보안 정책, PolicyEvaluator 및 Output Guard는
장애 대응이나 품질 개선을 이유로 우회하지 않는다.

코드, 콘텐츠 릴리스 및 RAG 버전의 호환성을 유지하며
검증된 이전 버전으로 롤백한다.

실제 운영 롤백은 아직 검증하지 않았다.

## 10. AWS 배포 전 점검

- [ ] 서비스 실행 환경 및 네트워크 설계.
- [ ] Django 내부 서비스 인증 및 접근 제한.
- [ ] Qdrant, Neo4j 내부 접근 제한.
- [ ] TLS 및 Secure Cookie.
- [ ] CORS 허용 Origin 제한.
- [ ] 비밀정보 안전한 저장 및 주입.
- [ ] 운영 DB 영속 저장 및 백업.
- [ ] 비공개 이미지의 서버 보호.
- [ ] 콘텐츠 버전 및 RAG 바인딩.
- [ ] 헬스체크, 로그 및 장애 알림.
- [ ] 배포 및 롤백 검증.
- [ ] 실제 브라우저 통합 테스트.

현재 로컬 통합 결과는 AWS 운영 환경 검증을 대체하지 않는다.

확장판은 Django 주소를 localhost:18004로 사용한다.
배포 구조에 따라 서비스 연결 설정의 변경이 필요할 수 있다.
이를 배포 전 확인한다.

## 11. 유지보수

NPC 변경 시 다음 계층의 영향도를 확인한다.

Persona -> Memory -> Input Security -> Retrieval
-> Output Guard -> Relevance -> Display -> Session.

콘텐츠 변경 시 승인 manifest, 카탈로그,
RAG 레코드 및 접근 정책의 일관성을 검증한다.

평가 결과 JSON, 토큰, 실제 사건 정답 및
보호된 원본은 접근 제한된 저장 공간에 관리한다.

## 12. 일정 및 완료 조건

| 일정 | 작업 |
|---|---|
| 11월 30일 | Day 10 백엔드 고도화 및 자동화 검증 |
| 12월 1일 | Day 11 실제 사이트 통합 및 배포 사전 검증 |
| 12월 2일 | Day 12 AWS 배포 목표 |
| 12월 3일 | Day 13 운영 및 발표 준비 |
| 12월 4일 | 최종 발표 |

위 일정은 계획이며 실제 완료 상태와 구분한다.

최종 운영 승인은 자연 플레이, 콘텐츠 검수,
Frontend 연동 및 AWS 검증 완료 이후 결정한다.

## 13. 관련 문서

- [최종 아키텍처](04-final-npc-architecture.md)
- [성능 평가](05-performance-evaluation.md)
- [개발 보고서](06-final-development-report.md)
- [통합 테스트](02-integration-test-results.md)
- [보안 검토](03-final-security-review.md)
