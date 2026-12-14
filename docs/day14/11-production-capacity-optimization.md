# CASE-001 운영 환경 동시접속 성능 개선 보고서

| 항목 | 내용 |
|---|---|
| 작성일 | 2026-12-14 |
| 프로젝트 | CASE-001 AI 크라임씬 |
| 관련 PR | #564 |
| 백엔드 병합 커밋 | c00357c |
| 운영 목표 | 동시접속 사용자 100명 |
| 최종 상태 | 운영 반영 및 스모크 테스트 완료 |
| 추가 EC2 증설 | 없음 |

## 1. 개선 목적

기존 EC2 인스턴스를 유지하면서 Nginx 공유 요청 제한과
OpenAI 동시 호출 병목을 개선한다.

NPC 대화 요청에 제한된 대기열을 적용하고 기존 세션 소유권,
Revision 검증 및 SQLite 원자적 저장 정책을 유지한다.

## 2. 운영 인프라

| 구성 요소 | 운영 구성 |
|---|---|
| AWS Region | ap-southeast-2 |
| EC2 | m7i-flex.large |
| CPU | 2 vCPU |
| RAM | 약 7.6 GiB |
| Root Volume | 96 GiB |
| Swap | 4 GiB |
| Frontend | S3 + CloudFront + OAC |
| Reverse Proxy | Nginx |
| Backend | FastAPI + Uvicorn |
| Uvicorn Worker | 1 |
| Content Management | Django |
| Game Database | SQLite |
| Vector Database | Qdrant |
| Graph Database | Neo4j |
| NPC LLM | OpenAI gpt-5.6-luna |
| Detective LLM | Ollama qwen3:1.7b |

## 3. 주요 성능 개선

| 항목 | 개선 전 | 개선 후 |
|---|---:|---:|
| 전체 API 요청률 | 30r/s | 60r/s |
| 전체 동시 연결 | 20 | 80 |
| 게임 생성 요청률 | 30r/m 공유 | 360r/m |
| 일반 진행 요청률 | 30r/m 공유 | 360r/m |
| NPC 선택 요청률 | 5r/s | 10r/s |
| NPC 대화 요청률 | 30r/m 공유 | 80r/m |
| NPC 대화 동시 연결 | 4 공유 | 20 |
| OpenAI 동시 호출 | 4 | 8 |
| 일일 호출 한도 | 10000 | 20000 |
| 누적 호출 한도 | 36080 | 50000 |
| NPC 대기열 | 없음 | 8 |
| NPC 대기 시간 | 없음 | 최대 5초 |

설정 한도의 증가율은 실제 처리 성능 증가율과 동일하지 않다.

## 4. Nginx 최종 제한 정책

| 분류 | Rate | Burst | Connection |
|---|---:|---:|---:|
| 전체 요청 | 60r/s | 60 | 80 |
| 게임 생성 | 360r/m | 15 | 12 |
| 일반 진행 | 360r/m | 24 | 16 |
| NPC 선택 | 10r/s | 20 | 8 |
| NPC 대화 | 80r/m | 16 | 20 |
| 기타 상태 변경 | 30r/m | 6 | 4 |

모든 제한은 서버 전체 공유 정책이다.
요청률 및 연결 제한 초과 시 HTTP 429를 반환한다.

게임 생성, 프롤로그 완료, 챕터 이동, E01~E29 증거 획득,
NPC 선택 및 NPC 대화를 별도 정책으로 분리한다.

E30 보호 증거, 열람 동의, 범인 지목 및 탐정 대화는
기타 상태 변경 정책을 유지한다.

## 5. NPC Admission Control

| 정책 | 설정 |
|---|---|
| 실행 슬롯 | 최대 8개 |
| 대기 슬롯 | 최대 8개 |
| 대기 Timeout | 5초 |
| 중복 세션 요청 | HTTP 409 |
| 대기열 포화 | HTTP 503 |
| 대기 시간 초과 | HTTP 503 |
| Feature Flag 기본값 | false |
| 운영 Feature Flag | true |

관련 구현 파일:

- backend/src/crimescene/api/app.py
- backend/src/crimescene/api/npc_admission.py
- backend/tests/test_npc_admission.py
- backend/tests/test_npc_admission_http.py

단일 프로세스 기반으로 구현되어 Worker 1개를 유지한다.
엄격한 FIFO 순서를 보장하지 않으며 대기 요청은 스레드를 점유한다.

## 6. OpenAI 정책

| 항목 | 최종 설정 |
|---|---:|
| 공급자 TPM | 2000000 |
| 공급자 RPM | 5000 |
| 일일 호출 | 20000 |
| 누적 호출 | 50000 |
| 세션당 호출 | 1000 |
| 질문당 호출 | 8 |
| 동시 호출 | 8 |
| 최대 입력 | 65536 Bytes |

일일 Quota는 UTC 기준으로 변경된다.
한국 시간 오전 9시가 일일 Quota 변경 시점이다.

Quota는 공급자 호출 전에 예약되므로 공급자 응답 성공 건수와
반드시 일치하지 않는다.

호출 횟수 제한은 비용 상한을 의미하지 않는다.

### 6.1 Quota 환경설정

파일: `/etc/case001/openai-capacity-quota.env`

    CRIMESCENE_OPENAI_DAILY_CALLS=20000
    CRIMESCENE_OPENAI_TOTAL_CALLS=50000

Drop-in:

`/etc/systemd/system/case001-fastapi.service.d/zzzz-case001-quota-capacity.conf`

    [Service]
    EnvironmentFile=/etc/case001/openai-capacity-quota.env

### 6.2 Runtime 환경설정

파일: `/etc/case001/runtime-capacity.env`

    CRIMESCENE_NPC_ADMISSION_ENABLED=true
    CRIMESCENE_OPENAI_MAX_CONCURRENT_CALLS=8

Drop-in:

`/etc/systemd/system/case001-fastapi.service.d/zzzz-case001-runtime-capacity.conf`

    [Service]
    EnvironmentFile=/etc/case001/runtime-capacity.env

API Key 및 실제 운영 인증 정보는 문서에 포함하지 않는다.

## 7. 성능 및 회귀 테스트

| 검증 항목 | 결과 |
|---|---:|
| 기본 API 부하 테스트 | 2483건 |
| 기존 NPC 회귀 | 124 passed |
| Admission 포함 회귀 | 133 passed |
| 최종 확장 회귀 | 166 passed |
| 최신 dev 통합 회귀 | 166 passed |
| GitHub Actions | SUCCESS |

### 7.1 NPC API 통합 부하 테스트

로컬 격리 환경에서 실제 NPC API, Admission Control,
Agent Adapter 및 원자적 저장 엔진을 사용하였다.

LLM 공급자와 내부 대화 생성은 Mock으로 대체하였다.

| 지표 | 결과 |
|---|---:|
| 가상 사용자 | 100명 |
| 완료 사용자 | 100/100 |
| HTTP 요청 | 700건 |
| NPC 대화 | 100건 |
| Mock SDK 호출 | 217회 |
| 최대 LLM 동시 호출 | 8 |
| NPC 평균 응답 | 5.739초 |
| NPC P95 | 10.243초 |
| NPC P99 | 18.716초 |
| 최대 응답 | 23.196초 |
| 대기 P95 | 2.040초 |
| 최대 대기 | 4.197초 |
| 일반 API P95 | 19ms 이하 |
| 대화 기록 정합성 | 100% |
| Revision 정합성 | 100% |
| Quota 정합성 | 100% |
| 예상하지 않은 오류 | 0건 |

100명이 20초 동안 유입되고 이후 120초 동안 질문을 분산 전송하였다.

처리량 및 정합성 기준은 통과하였다.
NPC P95 목표인 10초는 0.243초 초과하였다.

### 7.2 Nginx 격리 부하 테스트

| 항목 | 결과 |
|---|---:|
| 완료 사용자 | 100/100 |
| 정상 요청 | 700/700 |
| 정상 부하 HTTP 429 | 0건 |
| Mock NPC 평균 | 5.441초 |
| Mock NPC P95 | 9.802초 |
| API 분류 검증 | PASS |
| E30 기존 보호 정책 | PASS |
| 기타 변경 요청 과부하 차단 | PASS |
| 읽기 요청 격리 | PASS |

별도 Nginx 인스턴스와 Mock HTTP Upstream을 사용하였다.

### 7.3 과부하 방어 검증

- 동일 세션 중복 요청 차단
- 대기열 포화 차단
- 대기 Timeout 처리
- 비인가 세션 접근 차단
- 거절 요청의 DB 저장 방지
- 예외 발생 시 슬롯 반환
- 과부하 이후 정상 복구
- Feature Flag 비활성화 호환성

모든 대상 회귀 테스트를 통과하였다.

## 8. 실제 운영 스모크 테스트

| 항목 | 결과 |
|---|---:|
| 대상 NPC | C01 |
| 전체 질문 | 15 |
| 성공 | 15 |
| 실패 | 0 |
| HTTP 200 | 15 |
| 평균 응답 | 5.012초 |
| P50 | 5.642초 |
| P95 | 8.724초 |
| 최대 응답 | 8.724초 |
| Revision | 17 -> 32 |
| 대화 기록 | 6 -> 21 |
| 대화 기록 정합성 | PASS |
| 증거 데이터 유지 | PASS |

### 8.1 응답 처리 경로

| 경로 | 건수 |
|---|---:|
| GENERATED | 7 |
| GENERATED_RETRY | 1 |
| REFUSAL | 6 |
| APPROVED_FALLBACK | 1 |
| 합계 | 15 |

HTTP 처리 성공과 답변의 의미적 정확성은 구분한다.

이전 대화 회상 기능의 제한은 확인되었으나
추가 NPC 품질 개발은 이번 작업에서 제외한다.

### 8.2 응답 시간 비교

| 환경 | 평균 | P95 | 최대 |
|---|---:|---:|---:|
| 기존 운영 LLM 로그 | 6.023초 | 12.943초 | 40.482초 |
| 개선 후 Mock 부하 | 5.739초 | 10.243초 | 23.196초 |
| 개선 후 실제 스모크 | 5.012초 | 8.724초 | 8.724초 |

표본 수, 질문 구성 및 측정 환경이 다르므로
확정적인 성능 개선율로 해석하지 않는다.

## 9. 최종 운영 상태

측정 시점: 2026-12-14 14:52 KST

| 항목 | 결과 |
|---|---:|
| FastAPI | active |
| Django | active |
| Nginx | active |
| Ollama | active |
| Liveness | ok |
| Readiness | ready |
| CPU Idle | 98~100% |
| RAM 사용량 | 3.0 GiB |
| RAM 가용량 | 4.6 GiB |
| FastAPI 메모리 | 약 749 MiB |
| Swap 사용량 | 758 MiB |
| 디스크 사용량 | 63/96 GiB |
| 비정상 재시작 | 0 |
| OOM 로그 | 0건 |
| Nginx Limit 이벤트 | 0건 |
| Nginx Upstream 오류 | 0건 |
| HTTP Provider 오류 로그 | 0건 |

### 9.1 최종 Quota

| 항목 | 사용량 |
|---|---:|
| 일일 사용 | 48/20000 |
| 일일 잔여 | 19952 |
| 누적 사용 | 2332/50000 |
| 누적 잔여 | 47668 |

기존 Quota 사용 기록은 초기화하지 않았다.

### 9.2 동시접속 수용량 산정

사용자당 평균 2분마다 질문 1회,
OpenAI 활성 대화당 평균 SDK 호출 2.169회,
평균 총 토큰 6608.229개를 가정한다.

| 동접 사용자 | 질문/분 | 예상 SDK RPM | 예상 TPM |
|---|---:|---:|---:|
| 10 | 5 | 11 | 33041 |
| 30 | 15 | 33 | 99123 |
| 50 | 25 | 54 | 165206 |
| 80 | 40 | 87 | 264329 |
| 100 | 50 | 108 | 330411 |

모든 질문에서 OpenAI가 활성화된다고 가정한 추정치이다.

동시접속 사용자 100명을 운영 목표로 설정한다.
실제 운영 환경에서의 보장 SLA는 아니다.

## 10. 백업 및 무결성

Nginx 설정:

`/etc/nginx/conf.d/case001-cloudfront-api.conf`

최종 SHA256:

`941872a02600b87d7f80271565f25ef2b3ff2d80353630a15603d699bcf9e3eb`

Cutover 이전 백업:

`/var/backups/case001-capacity/20261214T054205Z/`

백업 파일:

- nginx-original.conf
- nginx-original.sha256

이전 개선 단계 백업:

- /var/backups/case001-nginx/case001-cloudfront-api.20261214T043402Z.bak
- /var/backups/case001-nginx/case001-progress.20261214T043550Z.bak

운영 Nginx 설정 원본과 인증 정보는 GitHub에 업로드하지 않는다.

## 11. 운영 점검 명령

### 11.1 서비스 상태

    systemctl is-active case001-fastapi
    systemctl is-active case001-django
    systemctl is-active nginx
    systemctl is-active ollama
    curl -fsS http://127.0.0.1:8000/health/live
    curl -fsS http://127.0.0.1:8000/health/ready

### 11.2 리소스

    uptime
    free -h
    df -h /
    vmstat 1 5

### 11.3 설정 무결성

    sudo nginx -t
    sudo sha256sum /etc/nginx/conf.d/case001-cloudfront-api.conf

### 11.4 운영 모니터링 대상

- HTTP 429, 503, 504
- NPC 응답 P95 및 최대 응답 시간
- OpenAI 일일 및 누적 Quota
- 공급자 오류
- Admission Control Timeout
- Nginx Upstream 오류
- 가용 메모리 및 Swap 입출력
- 디스크 사용량
- 비정상 재시작 및 OOM

## 12. 롤백 절차

1. 사용자 트래픽 및 운영 상태를 확인한다.
2. 배포 Lock 및 Quota 변경 Lock을 확보한다.
3. 현재 설정을 추가 백업한다.
4. 기존 백업의 SHA256을 검증한다.
5. nginx-original.conf를 운영 설정으로 복구한다.
6. nginx -t 검증 후 Nginx를 Reload한다.
7. Runtime Capacity Drop-in을 백업 후 비활성화한다.
8. systemctl daemon-reload를 실행한다.
9. FastAPI를 재시작한다.
10. Readiness 및 실제 적용 환경변수를 검증한다.

배포 Lock:

`/run/lock/case001-deploy.lock`

Quota 변경 Lock:

`/run/lock/case001-quota-upgrade.lock`

일반 Runtime 롤백 시 Quota 상향 설정은 유지한다.

| 항목 | 롤백 목표 |
|---|---|
| Admission Control | false |
| OpenAI 동시 호출 | 4 |
| 일일 Quota | 20000 유지 |
| 누적 Quota | 50000 유지 |

Quota 자체의 롤백은 별도로 수행하며,
이전 한도를 초과한 사용량이 없는지 확인해야 한다.

운영 DB 및 Quota 기록은 삭제하거나 초기화하지 않는다.

## 13. 비용 및 기술적 한계

- 추가 EC2 인스턴스 증설 없음
- 추가 EC2 인스턴스 비용 없음
- Mock 부하 테스트의 실제 OpenAI 호출 0회
- 실제 운영 스모크 테스트는 유료 호출 발생 가능
- 실제 RAG 및 OpenAI 기반 대규모 운영 부하 미검증
- 동접 100명 검증은 분산된 격리 부하 모델 기준
- 실제 SDK 성공률 및 토큰 사용량 로그 미관측
- Admission Control 거절 전용 모니터링 미구축
- 다중 Worker 확장 시 분산 동시성 제어 필요
- 본 문서는 운영 변경 기록이며 IaC 자동 적용은 미구현

## 14. 최종 결론

기존 EC2 인스턴스를 유지하면서 Nginx 요청 정책,
NPC Admission Control 및 OpenAI 호출 한도 개선을 완료하였다.

100명 가상 사용자 부하 테스트와 실제 운영 NPC 질문 15건을
정상 처리하였으며, 운영 점검 구간에서 서비스 장애는 관측되지 않았다.

동시접속 100명을 운영 목표로 유지한다.

동접 200명 테스트, NPC 대화 품질 추가 개발 및 EC2 증설은
이번 작업 범위에서 제외한다.
