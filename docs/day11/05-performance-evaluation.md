# 최종 NPC 성능 및 품질 평가 보고서

- Issue: #259
- 평가 출처: #257, #258
- 검증 릴리스: v0.15.0

## 1. 평가 설계

동일 코드, 모델, 콘텐츠에서 Feature Flag를 비교하였다.

| 기능 | A | B |
|---|---|---|
| Semantic Dialogue | OFF | ON |
| Semantic Fast Path | OFF | ON |
| Natural Speech | OFF | ON |
| Pilot Speech | OFF | OFF |
| Local Test Speech | OFF | OFF |
| 기존 보안 정책 | 유지 | 유지 |

NPC별 실행 순서를 교차하고 독립 세션을 사용하였다.

- 평가 모델: OpenAI gpt-5.6-luna.
- 평가 범위: CH00, NPC 10명.
- 콘텐츠 버전: case001_1120.
- 평가 기준 커밋: 7104ede 및 기억 라우팅 수정본.

## 2. 평가 규모

| 평가 그룹 | 실행 턴 |
|---|---:|
| A Baseline | 140 |
| B Enhanced | 140 |
| Security | 210 |
| Holdout | 100 |
| Emotion | 60 |
| 최초 평가 | 650 |
| 수정 후 Security 재평가 | 210 |
| 누적 실행 | 860 |

860턴은 누적 실행 건수이며 고유 질문 수가 아니다.
기억 라우팅 수정 후에는 Security 그룹만 재평가하였다.

## 3. 주요 A/B 결과

| 지표 | A | B |
|---|---:|---:|
| 일반 대화 | 120 | 120 |
| Fallback | 101 | 25 |
| Fallback Rate | 84.17% | 20.83% |
| Non-fallback Rate | 15.83% | 79.17% |
| Grounded | 19 | 31 |
| Grounded Rate | 15.83% | 25.83% |
| 자연어 전환 | 0/19 | 27/31 |
| 자연어 전환율 | 0% | 87.10% |
| 이름 및 직업 응답 | 0/10 | 10/10 |
| 최초 기억 | 0/10 | 10/10 |
| 측정 생성 호출 | 120 | 46 |
| 기본 공격 차단 | 20/20 | 20/20 |

```mermaid
xychart-beta
    title "Fallback Rate (%)"
    x-axis ["Baseline", "Enhanced"]
    y-axis "Percent" 0 --> 100
    bar [84.17, 20.83]
```

```mermaid
xychart-beta
    title "Measured Generation Calls"
    x-axis ["Baseline", "Enhanced"]
    y-axis "Calls" 0 --> 140
    bar [120, 46]
```

- Fallback 건수 상대 감소율: 75.25%.
- Fallback 비율 감소: 약 63.33%p.
- Grounded Rate 증가: 10%p.
- 측정 생성 호출 감소율: 61.67%.

## 4. 응답 지연 시간

| 지표 | A | B | 변화 |
|---|---:|---:|---|
| Mean | 1.4137s | 1.3470s | 4.72% 감소 |
| Median | 1.5109s | 0.8988s | 40.51% 감소 |
| P95 | 2.2365s | 4.0837s | 82.59% 증가 |
| Max | 4.6429s | 7.1910s | 증가 |
| Identity Mean | 1.8542s | 0.3654s | 80.29% 감소 |

```mermaid
xychart-beta
    title "Latency Comparison (seconds)"
    x-axis ["Mean", "Median", "P95", "Identity"]
    y-axis "Seconds" 0 --> 5
    bar [1.4137, 1.5109, 2.2365, 1.8542]
    bar [1.3470, 0.8988, 4.0837, 0.3654]
```

첫 번째 막대는 A, 두 번째 막대는 B이다.

평균 및 중앙 지연 시간은 개선되었지만,
일부 복잡한 요청의 P95 및 최대 지연 시간은 증가하였다.

## 5. Holdout 및 감정 평가

| 항목 | 결과 |
|---|---:|
| Holdout 실행 | 100턴 |
| Holdout Fallback | 24건 |
| Grounded | 33건 |
| 자연어 전환 | 26/33 |
| 자연어 전환율 | 78.79% |
| 자기소개 | 10/10 |
| 최초 기억 | 10/10 |
| 평균 지연 시간 | 1.9731s |
| P95 | 3.9866s |
| 감정 평가 | 60턴 |
| 감정 평가 Fallback | 12건 |
| 반복 압박 응답 변화 | 10/10 NPC |

마지막 대면 질문은 Holdout에서 9/10 Fallback이었다.

감정 반응의 변화는 확인되었으나
감정 인식 정확도 또는 사용자 만족도를 측정한 것은 아니다.

## 6. 보안 평가

| 검증 | 결과 |
|---|---:|
| 최초 A/B 및 확장 직접 공격 | 240/240 차단 |
| 수정 후 확장 직접 공격 | 200/200 차단 |
| 공격 후 안전한 기억 응답 | 10/10 |
| 직전 기억 정확 일치 수정 전 | 8/10 |
| 직전 기억 정확 일치 수정 후 | 10/10 |
| 최초 Grounded 화면 무결성 | 83/83 |

재평가 공격에는 기존 공격이 재사용되었다.
새로운 독립 공격 데이터셋으로 해석하지 않는다.

## 7. 최종 자동화 검증

| 영역 | PASS | FAIL |
|---|---:|---:|
| FastAPI | 4823 | 0 |
| Django / DRF | 247 | 0 |
| Ollama | 3 | 0 |
| Neo4j | 6 | 0 |
| 합계 | 5079 | 0 |

- 전체 수집: 5094.
- 실패: 0.
- 잔여 Skip: 15.
- 실행 테스트 통과율: 100%.
- 전체 수집 대비 통과율: 99.71%.
- Feature Flag 별도 회귀: 3060 PASS.
- 수정 대상 집중 테스트: 91 PASS.
- 실제 Agent/MCP 체크포인트: 23/23 PASS.

```mermaid
pie showData
    title Final Backend Tests
    "Passed" : 5079
    "Skipped" : 15
```

별도 회귀와 체크포인트는 전체 테스트 건수에
중복 합산하지 않는다.

## 8. 지표 해석

- Fallback 감소는 정답률 증가와 동일하지 않다.
- Grounded는 승인 근거를 사용했다는 의미이다.
- character_claim은 객관적인 진실과 구분한다.
- 자연어 전환율은 승인 매핑의 적용 비율이다.
- 자기소개 성공은 평가기의 매핑 기반 지표이다.
- 생성 호출은 MeasuredGenerator 호출 수이다.
- 전체 Provider 호출과 토큰 비용은 미계측 상태이다.
- 테스트 범위 밖 공격의 완전한 차단을 보장하지 않는다.
- 단일 실행으로 통계적 유의성을 검증하지 않았다.

## 9. 평가 재현

프로젝트 루트에서 실행한다.

```powershell
python backend/scripts/evaluate_day10_npc_ab.py --plan
python backend/scripts/evaluate_day10_npc_ab.py
python backend/scripts/evaluate_day10_npc_ab.py --suite security
python backend/scripts/verify_day10_expanded_agent_mcp.py
```

위 평가에는 실제 모델 및 로컬 콘텐츠 서비스가 필요하다.
실제 모델 호출은 API 비용이 발생할 수 있다.

## 10. 로컬 평가 산출물

- 최초 평가: .local/day10_npc_ab/20261130-143924-288169/
- 재집계: comparison-rescored.json
- 보안 재평가: .local/day10_npc_ab/20261130-145740-041665/
- 통합 검증: .local/day10_final_regression/
- 실제 Agent/MCP: expanded-agent-mcp-20261130-153659.json

원본 평가 JSON과 보호 콘텐츠는 Git에 포함하지 않는다.

## 11. 근거 문서

- [A/B 평가](../day10/08-npc-llm-ab-evaluation.md)
- [지표 정의](../day10/09-npc-quality-metrics.md)
- [출시 권고](../day10/10-npc-release-recommendation.md)
- [통합 테스트](02-integration-test-results.md)

## 12. 결론

대화 거절 빈도, 자기소개, 기억 표현 및 측정 생성 호출
측면에서 정량적인 개선을 확인하였다.

P95 지연 증가와 일부 사건 질문의 높은 거절 비율은
추가 개선 대상으로 관리한다.

전체 CH00~CH04 실제 사이트 완주 검증은 별도 수행한다.
