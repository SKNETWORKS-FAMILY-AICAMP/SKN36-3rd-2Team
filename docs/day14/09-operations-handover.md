# CASE-001 운영 및 유지보수 인수인계서

## 1. 인수인계 개요

| 항목 | 내용 |
|---|---|
| 프로젝트 | 마지막 기록: 졸업하지 못한 밤 |
| 서비스 | CASE-001 |
| 운영 환경 | AWS Staging |
| 기본 개발 브랜치 | dev |
| 검증 기준 커밋 | aa26937 |
| 콘텐츠 버전 | case001_1120 |
| 콘텐츠 릴리스 | v0.16.0 |
| 최종 기능 개선 PR | #321 |

## 2. 운영 구성

```mermaid
flowchart TD
    USER[Player Browser] --> WEB[Frontend]
    WEB --> NG[Nginx Reverse Proxy]
    NG --> FA[FastAPI]
    FA --> DJ[Django Content Service]
    FA --> STATE[Game State Storage]
    FA --> RAG[Retrieval Layer]
    RAG --> QD[Qdrant]
    RAG --> GRAPH[Neo4j]
    FA --> LLM[OpenAI API]
    GH[GitHub Actions] --> DEP[AWS Deployment]
    DEP --> FA
    DEP --> DJ
```

운영 구성도는 서비스의 논리적 관계를 나타낸다.
실제 포트, 경로 및 systemd Unit 이름은 기존 배포 문서와
AWS 인스턴스 설정을 기준으로 확인한다.

## 3. 일상 운영 점검

### 3.1 Git 상태

```bash
git status --short
git branch --show-current
git log -1 --oneline
```

작업 디렉터리의 변경 사항과 배포 대상 커밋을 확인한다.

운영 서버에서 임의의 git pull 또는 강제 초기화를 수행하지 않는다.
검증된 CI/CD 배포 절차를 우선 사용한다.

### 3.2 서비스 확인

```bash
systemctl --failed --no-pager

systemctl list-units \
    --type=service \
    --all \
    --no-pager | grep -Ei 'fastapi|django|case001|crime|nginx'

sudo nginx -t
```

실제 Unit 이름을 확인한 후 다음 명령을 사용한다.

```bash
sudo systemctl status <UNIT_NAME> --no-pager
sudo journalctl -u <UNIT_NAME> -n 100 --no-pager
```

UNIT_NAME은 실제 서비스 이름으로 교체한다.

### 3.3 리소스 상태 확인

```bash
uptime
free -h
df -h
ss -lnt
```

CPU 부하, 메모리 부족, 디스크 사용량 및
서비스 리스닝 상태를 확인한다.

## 4. 배포 운영 절차

1. dev 브랜치 변경 사항 검토
2. 자동화 테스트 및 보안 검사 확인
3. GitHub Actions 배포 Workflow 확인
4. 배포 결과 SUCCEEDED 확인
5. 실제 배포 커밋 확인
6. FastAPI 및 Django 서비스 상태 확인
7. Health 및 Readiness API 확인
8. 신규 게임 세션 생성 검증
9. NPC 대화 및 증거 획득 Smoke Test
10. 배포 결과 기록

배포 Workflow의 구체적인 이름 및 배포 명령은
저장소의 기존 설정을 기준으로 한다.

## 5. 장애 대응

| 증상 | 우선 확인 대상 |
|---|---|
| HTTP 401 | 인증 상태 및 토큰 |
| HTTP 403 | 세션 소유권, 접근 권한, 공개 조건 |
| HTTP 404 | API 경로, 리소스 존재 여부 |
| HTTP 409 | revision 및 게임 진행 조건 |
| HTTP 422 | 요청 데이터 스키마 |
| HTTP 429 | 요청 제한 및 LLM 사용량 |
| HTTP 500 | 백엔드 예외 로그 |
| HTTP 502 | Reverse Proxy와 Upstream 연결 |
| HTTP 503 | 서비스 준비 상태 및 콘텐츠 승인 조건 |
| NPC 응답 지연 | LLM, 검색 및 네트워크 지연 |
| NPC 응답 거절 | 권한 정책, 컨텍스트, 생성 검증 |
| 챕터 진행 불가 | 선행 증거, 목표, 진행 조건 |

일부 오류 응답은 설계된 접근 제어 결과일 수 있다.
HTTP 상태 코드만으로 서비스 장애라고 판단하지 않는다.

## 6. 콘텐츠 운영

콘텐츠 변경 시 다음 순서를 유지한다.

1. 원본 스토리 및 증거 변경 검토
2. 콘텐츠 스키마 검증
3. 참조 관계 및 선행 조건 검증
4. 콘텐츠별 승인 상태 확인
5. RAG 데이터 및 Graph 정합성 확인
6. 신규 릴리스 작성
7. Staging 반영
8. 실제 게임 진행 검증

다음 작업을 임의로 수행하지 않는다.

- 운영 DB 직접 수정
- 모든 콘텐츠의 일괄 승인
- 접근 제한 정책 비활성화
- 검증되지 않은 정답 원장 공개
- 보호 RAG 컬렉션 삭제
- 기존 릴리스 데이터 덮어쓰기

## 7. NPC 운영 및 대화 품질

NPC 응답 문제가 발생하면 다음 항목을 순서대로 확인한다.

1. 생성형 엔진 활성화 상태
2. NPC Persona 및 지식 카드
3. 현재 게임 상태
4. 정보 공개 가능 여부
5. 검색된 컨텍스트
6. LLM 호출 결과
7. 생성 응답 검증 및 거절 사유

응답을 쉽게 생성하도록 만들기 위해
스포일러 방지 정책을 우회하지 않는다.

## 8. 데이터 및 백업

운영자가 관리해야 하는 주요 데이터:

- Django 콘텐츠 저장소
- 게임 세션 및 진행 상태 저장소
- Qdrant 컬렉션
- Neo4j 관계 데이터
- 콘텐츠 릴리스 및 Manifest
- 환경 설정과 서비스 실행 설정

백업은 각 저장소의 일관성을 보장하는 공식 절차를 사용한다.
실행 중인 DB 파일을 단순 복사하는 방식은 백업 완료로 간주하지 않는다.

백업 이후 별도의 환경에서 복구 가능 여부를 확인한다.
자동 백업 및 재해 복구 검증 여부는 기존 운영 문서에서 확인한다.

## 9. 보안 운영

- API Key 및 서비스 토큰을 Git에 커밋하지 않는다.
- 실제 환경 변수 값을 문서에 기록하지 않는다.
- 서버 접근 권한은 최소 권한으로 관리한다.
- DB와 내부 콘텐츠 API를 불필요하게 외부에 공개하지 않는다.
- 운영 로그에 보호 증거, 정답 및 인증 정보가 노출되지 않도록 한다.
- 보안 사고 발생 시 관련 자격 증명을 폐기 또는 교체한다.
- 운영자 및 배포 권한을 구분한다.

## 10. 배포 실패 및 롤백

1. 추가 배포 중단
2. 실패한 배포 커밋 및 Workflow 확인
3. 서비스 로그와 오류 범위 확인
4. 마지막 정상 배포 버전 확인
5. DB 및 콘텐츠 릴리스 호환성 확인
6. 기존 검증된 롤백 절차 수행
7. Health 및 Readiness 확인
8. 신규 세션과 핵심 게임 경로 재검증

코드만 되돌렸을 때 DB 스키마 및 콘텐츠 버전이
호환되지 않을 수 있으므로 무조건적인 git reset은 금지한다.

## 11. 운영 인수인계 체크리스트

- [ ] GitHub 저장소 접근 권한 확인
- [ ] AWS 관리 권한 확인
- [ ] GitHub Actions 실행 및 조회 권한 확인
- [ ] 실제 systemd Unit 이름 확인
- [ ] 환경 설정 및 Secret 관리 위치 확인
- [ ] Health / Readiness API 경로 확인
- [ ] 콘텐츠 릴리스 관리 절차 확인
- [ ] DB 및 검색 저장소 백업 절차 확인
- [ ] 정상 배포 및 롤백 절차 확인
- [ ] 기술적 한계 문서 확인

체크리스트는 실제 인수인계 담당자의 확인 이후 완료 처리한다.

## 12. 최종 운영 기준

- 개발 기준: dev
- 검증 기준 커밋: aa26937
- 배포 기준: GitHub Actions
- 콘텐츠 기준: v0.16.0
- 운영 환경: AWS Staging

운영 환경의 실제 주소, Secret, 배포 경로 및 서비스 이름은
기존 승인된 운영 설정을 참조한다.
