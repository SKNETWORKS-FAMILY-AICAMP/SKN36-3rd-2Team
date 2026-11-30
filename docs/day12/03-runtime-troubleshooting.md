# Day12 - Runtime 장애 대응 및 실행 가이드

## 1. 목적

현장 조사 통합 테스트 과정에서 발생한 실행 환경 문제와
해결 방법을 기록한다.

검증 범위는 로컬 통합 테스트 환경이다.

## 2. 서비스 구성

~~~text
Frontend :5173
    |
    v
FastAPI :8000
    |
    +-- Django Content Service :18004
    +-- Qdrant :6333
    +-- Neo4j :7687
    +-- Ollama :11434
    +-- SQLite Game State
~~~

## 3. 장애 대응 기록

| 장애 | 원인 | 조치 |
|---|---|---|
| HTTP 403 | 내부 서비스 토큰 인증 실패 | 기존 토큰을 Django 실행 환경에 설정 |
| ModuleNotFoundError | Django 전용 Python 미사용 | 가상환경 Python 직접 지정 |
| HTTP 404 | 승인 릴리스 없는 기본 DB 연결 | 기존 승인 DB 설정 사용 |
| IndentationError | 대화형 Django Shell에 여러 줄 코드 전달 | shell -c 또는 독립 Python 사용 |
| KeyError | ISSUE165_RELEASE_ROOT 누락 | 필수 환경변수 설정 |
| E12 점수 검증 실패 | 테스트 기대값 오류 | 승인 Manifest 기반 검증 |

## 4. 기본 DB 및 승인 DB 구분

| 항목 | 기본 DB | 승인 DB |
|---|---|---|
| Settings | config.settings | issue165_settings |
| DB | db.sqlite3 | issue165.sqlite3 |
| CASE-001 | DRAFT | PUBLISHED |
| 등록 릴리스 | 0 | 15 |
| v0.15.0 | 없음 | 존재 |

기존 승인 DB의 SQLite integrity_check 결과는 ok이다.

새로운 콘텐츠 승인이나 임의 게시 처리 없이 기존 승인 환경을
사용하여 HTTP 404 문제를 해결하였다.

## 5. 기존 승인 환경 파일

프로젝트 루트 기준:

~~~text
.local/case001_1120_release/
    issue165.sqlite3
    issue165_settings.py
    release-review.v0.15.0.json
    service-token.txt
~~~

해당 파일은 로컬 실행 및 승인 데이터이므로
Git 저장소에 추가하지 않는다.

토큰 원문은 콘솔, 로그, 문서, PR에 출력하지 않는다.

## 6. 가상환경 구분

~~~text
backend/.venv/Scripts/python.exe
backend/django_service/.venv/Scripts/python.exe
~~~

FastAPI와 Django는 각각의 가상환경을 사용한다.

PowerShell의 활성화 상태에 의존하지 않고 Python 실행 파일을
직접 지정하는 방식을 권장한다.

## 7. Django 실행 절차

프로젝트 루트의 PowerShell에서 실행한다.

~~~powershell
$releaseRoot = (Resolve-Path ".local/case001_1120_release").Path

$env:ISSUE165_RELEASE_ROOT = $releaseRoot
$env:PYTHONPATH = "$releaseRoot;$PWD\backend\django_service"

$env:DJANGO_CONTENT_SERVICE_TOKEN = (
    Get-Content "$releaseRoot/service-token.txt" -Raw -Encoding UTF8
).Trim()

.\backend\django_service\.venv\Scripts\python.exe `
    backend/django_service/manage.py `
    check --settings=issue165_settings

if ($LASTEXITCODE -ne 0) {
    throw "Django system check failed"
}

.\backend\django_service\.venv\Scripts\python.exe `
    backend/django_service/manage.py `
    runserver 127.0.0.1:18004 `
    --settings=issue165_settings `
    --noreload
~~~

별도 터미널에서 확인:

~~~powershell
Invoke-RestMethod "http://127.0.0.1:18004/api/health/"
~~~

## 8. FastAPI 실행 절차

별도 PowerShell 터미널을 사용한다.

프로젝트 루트 기준:

~~~powershell
$releaseRoot = (Resolve-Path ".local/case001_1120_release").Path

$env:CRIMESCENE_EXPANDED_RELEASE_VERSION = "v0.15.0"

$env:CRIMESCENE_EXPANDED_DB_PATH = Join-Path `
    $releaseRoot "issue274_integration.sqlite3"

$env:CRIMESCENE_COOKIE_SECURE = "false"
$env:CRIMESCENE_CORS_ORIGINS = "http://127.0.0.1:5173"

$env:CRIMESCENE_REQUIRE_EXPANDED_TRUTH = "false"

Set-Location backend

.\.venv\Scripts\python.exe -m uvicorn `
    crimescene.api.expanded_main:app `
    --host 127.0.0.1 `
    --port 8000
~~~

위 설정은 로컬 현장 조사 테스트에만 사용한다.

실제 배포 환경에서는 HTTPS, Secure Cookie, 허용 Origin,
정답 원장 필수 여부, 비밀 환경변수 및 릴리스 정책을
배포 요구사항에 맞게 별도로 검토해야 한다.

## 9. FastAPI Health Check

~~~powershell
Invoke-RestMethod "http://127.0.0.1:8000/health/live"
Invoke-RestMethod "http://127.0.0.1:8000/health/ready"
~~~

검증 결과:

~~~text
ok
ready
~~~

## 10. Release Manifest 검증 결과

~~~text
RELEASE MANIFEST: VERIFIED
CONTENT VERSION: case001_1120
APPROVED EVIDENCE: 28
APPROVED ACTIONS: 22
TRUTH APPROVED: False
PUZZLE APPROVED: False
inspect-e21-a APPROVED: True
inspect-sensor-record APPROVED: True
inspect-emergency-door-record APPROVED: True
~~~

## 11. 보호 콘텐츠 정책

현재 릴리스에서 정답 원장 및 자금 공백 퍼즐은
승인되지 않은 상태이다.

미승인 콘텐츠를 임의로 생성하거나 승인 상태를 변경하지 않았다.

해당 파일의 부재는 이번 현장 조사 테스트의 차단 조건은
아니지만, 전체 게임 출시 검증에는 별도의 확인이 필요하다.

## 12. 재발 방지

- 서비스별 Python 실행 파일 명시
- Django settings 모듈 명시
- 승인 DB 연결 여부 선행 확인
- 콘텐츠 릴리스 버전 명시
- FastAPI 실행 전 Release Manifest 확인
- 실제 점수 검증 시 승인 Manifest 사용
- 통합 테스트 전용 게임 상태 DB 사용
- 로컬 테스트 환경변수와 정식 배포 환경변수 분리
- 승인 정책 및 데이터 무결성 유지

## 13. 결론

모든 실행 환경 장애를 해결한 후 실제 현장 조사
통합 검증 64개 항목을 통과하였다.

이번 장애 해결 과정에서 기존 승인 콘텐츠의 재게시,
점수 수정 또는 권한 정책 변경은 수행하지 않았다.

## 최종 브라우저 장애 분석 (2026-12-01)

| 현상 | 원인 또는 확인 상태 |
|---|---|
| Evidence Available 503 | 기존 정책 초기화 계약과 확장판 획득 계약 불일치 |
| Timeline 404 | 현재 백엔드 런타임에 경로 미등록 |
| NPC 원문 인용 | 기존 출력 검증 계약이 정확한 원문 인용 강제 |
| NPC 회피 응답 | 공통 Fallback 반환, 요청별 발생 사유 추가 분석 필요 |
| 기존 세션 404 | 기존 브라우저 세션과 테스트 DB 불일치 가능성 |
| 힌트 영문 혼용 | MCP 힌트 코드에 영문 문구 하드코딩 |
| 퍼즐 403 | 현재 상태에서 접근 제한, 정확한 분기 추가 검증 |
| CH04 409 | 챕터 진행 조건 미충족 |

승인된 정책, 콘텐츠 무결성 검증 및 스포일러 보호를
장애 해결 과정에서 우회하지 않는다.

이 절은 이전 장애 및 검증 예정 상태를 갱신한다.

후속 작업: [개선 백로그](05-backend-frontend-improvement-backlog.md)
