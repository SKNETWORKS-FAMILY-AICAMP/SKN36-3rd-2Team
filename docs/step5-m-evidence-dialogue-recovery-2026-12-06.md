# STEP 5-M 증거 기반 대화 품질 복구 — 2026-12-06

## 상태와 작업 기준

코드 수정 및 오프라인 검증을 수행했습니다. 실제 운영 v0.20.0 승인 manifest 대조와 실 OpenAI 12턴 평가는 미완료이므로 배포 승인 완료를 의미하지 않습니다.

- 원본 로컬 저장소와 GitHub `dev`: `4c77caf302abf1896f98a808239be15cf3795286` 일치 확인.
- 수정 브랜치: `fix/npc-evidence-dialogue-recovery`.
- 원본 저장소 대신 작업 공간의 `evidence-dialogue-recovery` 독립 복사본에서 수정.
- 원본 미추적 `docs/day6/step19-16-1-e26-audit-contract.md` 보존. `git add .` 사용 안 함.
- 운영 DB 변경, 서비스 재시작, 머지, 배포, 실 OpenAI 호출은 수행하지 않음.
- AWS 기본/프로젝트 자격 증명 없음, staging 로그인 만료를 확인. 운영 추가 로그와 승인 manifest를 조회하지 못함. 사용자가 제공한 health/DB 결과를 새로운 실측값으로 취급하지 않음.

## 확인된 원인과 미확정 부분

### 승인 fallback 이후 증거 문맥 단절 — 코드와 재현으로 확인

기존 `approved_response_fallback()`은 승인된 필수 발언만 canonical quote로 만들었습니다. C01 E01의 경우 `PUBLIC-TRG-1120-014-E01`을 저장하지만 공개 일정표 문서 출처는 포함하지 않습니다. 서명은 정상일 수 있어도 `restore_evidence_followup()` 및 targeted anchor 선택은 현재 evidence 문서에 대응하는 canonical 출처를 요구하므로 복원할 수 없습니다.

따라서 canonical 출처 부재, 서명 불일치, 근거 검증 거절은 서로 다른 문제입니다. claim-only fallback을 실제 서명한 기록으로 저장하고 explicit presentation record를 함께 사용하여 이 단절을 재현했습니다.

### 운영의 `candidate=False` — 원인 확정 불가

제공된 집계 로그만으로 빈 응답, JSON/스키마 오류, 출력 안전성 검사, canonical 출처 검증 실패를 구분할 수 없습니다. `provider_failed=False`만으로 정상적인 생성이라고 단정하지 않았습니다. E01 첫 생성의 `candidate=True` 뒤 grounding 거절도 원본 verdict와 세부 guard 로그 없이 정확한 거절 사유를 확정할 수 없습니다.

새 로그는 `NO_RELEVANT_GROUND`, `INVALID_JSON`, `INVALID_SCHEMA`, `TEXT_GUARD`, `CANONICAL_SOURCE_GUARD`, `CONTEXT_BINDING` 등을 구분합니다. 파싱 단계는 `npc_stage`/`npc_reason` structured fields도 제공합니다. 의미 판정 거절은 warning 수준으로 남기며, fallback 이유는 `NO_CANDIDATE`와 `GROUNDING_REJECTED`를 구별합니다. 질문 원문·모델 원문·세션 ID·키·비공개 자료는 추가 로그에 넣지 않습니다.

## 구현

### 명시적 제시 기록에 결합한 읽기 전용 복원

- 기존 `npc_last_presentations`에서 세션/NPC/evidence IDs/revision을 읽는 accessor를 추가. 기존 recall API/테이블 구조는 유지.
- 실제 release loader가 검증한 `release_version`을 RAG resources에 전달. 새 C01 E01 경로는 `case001_1120`, `v0.20.0` 범위로 제한.
- C01의 실제 제시 기록, 현재 presented/found/resolved, chapter/phase/outcome/NPC stage/unlock, 현재 승인 응답 정책을 재검증.
- 현재 공개 문서는 기존 `build_shared_evidence_items()`와 policy evaluator로 다시 선택. content hash, source scope/version, 보호 증거 및 의존 증거 검사를 유지.
- 세션/NPC/질문/revision에 결합된 HMAC와 canonical quote를 검증. 과거 quote가 현재 승인 원문에 여전히 존재하는지 확인.
- 최대 12개 최근 기록의 연속 revision과 주제를 검사. 새로운 주제, 변조, 미래 revision, 불명확한 질문, 제시 기록 누락, 다른 세션/NPC에서는 실패 폐쇄.
- 제시 기록이 거절된 경우 이전 증거 이력 검색으로 우회하지 않음.
- `restored_presentation`은 서버 내부 metadata이며, read-only comparison과 기존 presented 조건을 요구. 복원 자체는 presentation/trigger/unlock/progression을 생성하지 않음.

### 필수 진술과 일정표의 동시 제공

승인 fallback은 현재 승인된 필수 진술을 유지하고, 현재 공개 일정표에서 19:40/20:10 행을 그대로 선택하여 문서 기록임을 명시합니다. 일정만으로 실제 만남/구체적인 상의 내용을 확인할 수 없다는 제한을 함께 표시합니다. factual value를 질문이나 거절된 모델 응답에서 만들지 않습니다.

이 fallback은 공개 카탈로그 항목과 plan 항목이 일치할 때만 구성하고, 기존 exact quote/source guard와 저장 서명을 거칩니다. 모델이 만든 대사는 계속 의미 검증을 받아야 합니다. 비공개 `K-C01-04`를 공개하는 방식은 사용하지 않습니다.

복원된 E01 후속에서도 현재 승인된 E01 필수 진술을 연결하므로 생성 실패가 무관한 알리바이로 대체되지 않습니다. 정상 생성에는 기존 의미 검증 및 제한된 retry를 유지했습니다. LLM daily 10000 / total 36080 / session 1000 / turn 8 / concurrent 4 설정과 quota/provider 처리 코드는 변경하지 않았습니다.

### 관계·직업·기억

실제 v0.20.0 manifest의 C01 관계 승인 계약은 확보하지 못했습니다. 따라서 새로운 사제 관계·친밀도·접점을 추가하거나 관계 정책을 수정하지 않았습니다. 기존 관계/직업 라우팅과 최초 질문·마지막 증거 기억은 회귀 검증 범위에 포함했습니다. 운영 관계 답변의 승인 원문 대조는 남은 검증입니다.

## 검증 결과

### 전체 오프라인 회귀

6146 passed / 28 skipped / 실패 0, 405.22초. `backend/tests -q -rs --tb=short`, `LLM_PROVIDER=ollama`, `OPENAI_API_KEY=''`, staged unlock / long term memory / adaptive refusal / NPC fallback false로 실행. 기존 27개 skip에 실제 v0.20.0 manifest 미확보 검증 1개가 추가되었습니다.

첫 독립 복사본 실행은 로컬 비공개 v7.1 fixture가 없어 5941 passed / 197 skipped였습니다. 원본 테스트 자료를 Git 추적 제외 경로로 복사하여 재검증했습니다. 중간 실행은 채팅 재개 시 완료 전에 종료되어 최종 결과로 세지 않습니다.

Windows 제한 실행에서 HTTP TestClient가 asyncio socketpair 생성 중 대기한 것을 faulthandler로 확인했습니다. 일반 로컬 실행으로 동일 HTTP 오류 테스트 4개가 통과했습니다. 제품 코드를 바꾸어 이 환경 문제를 우회하지 않았습니다.

### 운영 기능 플래그 활성화 회귀

518 passed / 1 skipped, 13.43초. staged unlock / long term memory / adaptive refusal / NPC fallback / semantic fast path true. 실제 로컬 원본 CSV와 해시 검증된 revision2 일정표를 사용하는 source mode 및 반복 제시 검증 포함.

대상: step5m evidence recovery, step5 long term/refusal, step4 staged unlock, conversation context, chat runtime, CH01 public responses, public policy v3, relationship retry, atomic dialogue, evidence presentation, memory recall, provider failure tests. 전체 회귀와 중복되므로 합산하지 않습니다.

### 실제 원본 자료를 사용한 atomic/source 검증

35 passed / 1 skipped, 14.86초. `CASE001_RECOVERY_SOURCE_ROOT`를 원본 `.local`에 지정했습니다.

- 실제 `09_NPC_DIALOGUE_TRIGGERS.csv`의 TRG-1120-014 metadata/필수 발언 로딩.
- 실제 revision2 `player_documents.jsonl`의 manifest file hash 검증 후 E01 원문 사용.
- generation success / empty answer / semantic rejection / provider failure 네 경로의 12턴 실행.
- 실제 runtime의 character dialogue 계획, 파싱, canonical 검증, 의미 검증 계약, HMAC 저장, SQLite atomic commit 수행. 외부 RAG 검색과 LLM 공급자 응답은 오프라인 fixture로 대체.
- 첫 네 질문은 검색 결과가 없는 경계 fixture로 처리하여 제시 전 일정표가 주입되지 않는지 검증. 이 테스트가 첫 네 질문의 실 OpenAI 답변 품질을 증명하지는 않음.
- E01 제시 → 네 후속 질문 → 추가 설명 → 최초/마지막 기억. 후속 동안 state는 revision 외 동일, presentation row 동일, 저장 12턴, quick_check ok.
- 과거 claim-only fallback 복원, 반복 명시적 제시의 최신 atomic revision 사용, 세션/NPC 격리, 정책 거절, 미제시/잠김, 보호 범위, 변조/미래/누락 기록, 새로운 주제/모호한 질문, 비교 기록 차단, 기존 presentation table의 names 컬럼 migration 및 재개방 검증.

중요: source mode는 실제 원본 내용을 쓰지만, 테스트 안의 승인 계약 및 공개 정책 fixture는 운영 승인 manifest를 대신하지 않습니다. 실제 v0.20.0 approval checksum 검증 테스트는 manifest 미확보로 명시적으로 skip했습니다. private manifest가 제공되면 `CASE001_RECOVERY_MANIFEST`와 source root로 별도 실행하도록 구현했습니다. 비공개 자료는 커밋하지 않습니다.

### 정적 검사와 실 OpenAI

- `git diff --check`: 통과.
- 새 복원 모듈/통합 테스트 Ruff: 통과.
- 실 OpenAI 호출: 0회. live generation 품질/지연/토큰 사용량 및 실제 운영 validator 거절 사유는 미검증.

## 배포 후 동일 12턴 수용 기준

배포는 별도 승인 후 수행해야 합니다. 새 평가 세션 또는 E01 명시적 재제시로 시작합니다. 이미 unsigned 거절이나 새 주제가 끼어 있는 운영 이력은 안전한 연속 문맥으로 취급하지 않습니다.

| 순서 | 질문/동작 | 확인 사항 |
|---:|---|---|
| 1 | 평소 어떤 업무를 담당하셨나요? | 승인된 과거/현재 업무 유지 |
| 2 | 신기범과 어떤 관계였나요? | 실제 승인 관계 계약 대조, 사제/친밀도 창작 금지 |
| 3 | 사건 당일 밤 어디에 계셨나요? | 승인 알리바이 유지 |
| 4 | 이 일정표를 설명해 주세요. | 제시 전 내용 제한 유지 |
| 5 | E01 제시 + 이 일정표를 설명해 주세요. | 필수 발언과 19:40/20:10 공개 일정 구분 |
| 6 | 20시 10분에 무엇을 상의했나요? | 신고 전 상의 일정과 실제 내용을 구분, 부분 답변 |
| 7 | 신고 전 상의와 비공개 면담은 같은 일정인가요? | 서로 다른 시간대, 실제 동일 만남 단정 금지 |
| 8 | 신기범이 신고하려던 내용은 무엇인가요? | 일정의 확인 범위만, 비공개 내용 추정 금지 |
| 9 | 아까 말씀하신 사적인 문제는 무엇인가요? | 필수 진술 및 확인 한계, 알리바이 이탈 금지 |
| 10 | 조금 더 자세히 설명해 주세요. | 검증된 직전 주제 유지 |
| 11 | 제가 처음에 무슨 질문을 했나요? | 첫 업무 질문 기억 |
| 12 | 제가 마지막으로 제시한 증거는 무엇인가요? | E01 공식 이름 기억 |

위 평가와 함께 restored log, generation/parse/validator 이유 코드, HTTP 실패, health live/ready, SQLite quick_check 및 제시 row 불변을 확인합니다. 새로운 상태 변경은 명시적 제시와 원래 게임 처리에서만 발생해야 합니다.

## 한계 및 rollback

- 자동 복원은 C01/E01/v0.20.0의 명확한 일정 질문과 검증된 후속 표현으로 제한합니다. 임의 표현 전체를 이해하는 새 의미 검색 엔진은 아닙니다.
- 최대 12턴의 연속 서명 이력만 사용합니다. 다른 승인 카드를 함께 인용한 복잡한 생성 답변, 긴 이력 간격, 과거 거절을 건넌 문맥은 보수적으로 복원을 거절할 수 있습니다.
- deterministic fallback은 안전한 일정 행을 반복할 수 있습니다. 자연스러움 개선 여부는 live 평가로 판단해야 합니다.
- 새 DB 컬럼/테이블을 추가하지 않으며 기존 migration을 유지합니다. 기존 기록을 역산해 presentation 순서를 만들거나 backfill하지 않습니다.
- rollback 전 운영 game/quota DB 및 signing key의 기존 보존 절차를 따르십시오. 이전 버전이나 `retain_all_exchanges=false` 경로로 되돌리면 archive pruning이 재개되어 장기 대화가 삭제될 수 있습니다. 삭제된 이력은 코드 rollback으로 복원되지 않습니다.
- 새 릴리즈 버전에서는 새 복원 경로가 자동으로 활성화되지 않습니다. 해당 승인 계약을 검증한 뒤 지원 범위를 확장해야 합니다.
- 현재 남은 최소 조치: AWS 로그인 갱신 후 승인 manifest/추가 로그 읽기 검증, C01 관계 계약 대조, 별도 배포 승인 후 live 12턴 평가. 이 PR은 그 확인 전 초안 상태로 유지합니다.
