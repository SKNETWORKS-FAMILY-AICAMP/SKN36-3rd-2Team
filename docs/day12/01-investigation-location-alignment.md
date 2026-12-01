# Day12 - 현장 조사 장소 및 Action 정합성

## 1. 개요

- 프로젝트: 마지막 기록: 졸업하지 못한 밤
- 사건: CASE-001
- 콘텐츠 버전: case001_1120
- 검증 릴리스: v0.15.0
- 작성일: 2026-12-01
- 담당 영역: Backend
- 관련 이슈: #272, #273, #274

## 2. 작업 목적

프론트엔드 현장 이미지 개편에 대응하여 조사 장소와
서버 Action 매핑의 정합성을 확보한다.

기존 증거 획득 규칙, 챕터 접근 제어, 점수 정책,
세션 상태 및 콘텐츠 승인 정책은 유지한다.

## 3. 관련 구현 이력

| 이슈 | 작업 | 상태 |
|---|---|---|
| #272 | 조사 장소 Action 매핑 변경 | 병합 완료 |
| #273 | 현장 조사 회귀 테스트 추가 | 병합 완료 |
| #274 | 실제 서버 통합 검증 및 문서화 | 진행 중 |

관련 PR:

- #275: Investigation location alignment
- #276: Investigation location regression

## 4. 주요 변경 사항

### 4.1 E21 조사 위치 변경

| 구분 | 기존 | 변경 |
|---|---|---|
| 증거 | E21 | E21 |
| Action | inspect-e21-a | 동일 |
| 장소 | desk | security |
| 챕터 | CH03 | 동일 |
| 점수 | 2 | 동일 |

조사 장소 매핑만 변경하며 Action ID와 콘텐츠 계약은 유지한다.

### 4.2 E21 및 E25 독립 조사

보안 통제실에서 다음 두 Action을 제공한다.

- inspect-e21-a
- inspect-emergency-door-record

동일한 장소 또는 UI 단말에서 제공하더라도 각 Action의
활성화 조건은 서버에서 독립적으로 평가한다.

### 4.3 E23 조사 표현 변경

E23은 기존 stairs 장소 및 inspect-sensor-record
Action을 유지한다.

프론트엔드 조사 표현은 계단 난간에서 감지 센서로 변경한다.

## 5. 최종 현장 조사 계약

| Evidence | Chapter | Location | Action ID | Score |
|---|---|---|---|---:|
| E11 | CH01 | album | inspect-e11-a | 1 |
| E12 | CH02 | student | inspect-e12-a | 1 |
| E13 | CH02 | records | inspect-e13-a | 2 |
| E14 | CH02 | admin | inspect-e14-a | 3 |
| E19 | CH01 | desk | inspect-e19-a | 1 |
| E20 | CH01 | office | inspect-e20-a | 2 |
| E21 | CH03 | security | inspect-e21-a | 2 |
| E23 | CH03 | stairs | inspect-sensor-record | 3 |
| E25 | CH03 | security | inspect-emergency-door-record | 2 |

- 주요 장소: 7개
- 세부 공간: 5개
- 공개 현장 조사 Action: 9개
- 해당 증거의 총점: 17점

점수는 승인된 v0.15.0 Release Manifest를 기준으로 한다.

## 6. 장소 조회 API

GET /api/games/{sessionId}/locations

서버는 장소 및 세부 공간별 Action과 현재 세션에서의
available 상태를 반환한다.

프론트엔드는 available 값을 기반으로 조사 버튼을 제어한다.

UI의 버튼 활성화 상태만으로 접근 권한을 보장하지 않으며,
실제 조사 요청 시 서버가 권한을 다시 검증한다.

## 7. 현장 조사 API

POST /api/games/{sessionId}/investigations/{actionId}

Request:

~~~json
{
  "expectedRevision": 5
}
~~~

Response 주요 필드:

| Field | Description |
|---|---|
| evidenceId | 획득 대상 증거 |
| created | 신규 획득 여부 |
| score | 현재 누적 점수 |
| total | 전체 수집 가능 점수 |
| revision | 갱신된 상태 버전 |

조사 장소 변경으로 인한 신규 요청 필드 또는
기존 API 주소 변경은 없다.

## 8. Action 수준 선행 조건

| Action | Chapter | 선행 증거 |
|---|---|---|
| E11 | CH01 | 없음 |
| E12 | CH02 | E11 |
| E13 | CH02 | E12 |
| E14 | CH02 | E13 |
| E19 | CH01 | 없음 |
| E20 | CH01 | E19 |
| E21 | CH03 | 없음 |
| E23 | CH03 | E21 또는 E22 |
| E25 | CH03 | E23 |

위 표는 Action 수준의 선행 조건이다.

실제 획득에는 콘텐츠 승인, 세션 접근 권한, 챕터 상태,
Revision 및 기타 획득 정책도 적용된다.

## 9. 보안 및 상태 관리

- 서버 중심 권한 검증
- 콘텐츠 승인 정책 유지
- 챕터별 접근 제한
- 선행 증거 조건 검증
- 동일 증거 중복 획득 방지
- 중복 점수 지급 방지
- 이전 Revision 요청 거부
- 세션 기반 상태 관리
- 미승인 콘텐츠의 공개 제한

## 10. 프론트엔드 연동 상태

확인 기준: 2026-12-01

프론트엔드 작업 브랜치:

feature/269-front-a-field-image

| 항목 | 확인 결과 |
|---|---|
| E21 보안 통제실 이동 | 프론트엔드 수정 대기 |
| E25 보안 통제실 유지 | 반영 확인 |
| E23 감지 센서 표현 | 반영 확인 |
| 확대 전용 지점 4개 제거 | 반영 확인 |
| 층간 이동 표현 변경 | 반영 확인 |
| 브라우저 통합 테스트 | 미실행 |
| E15 및 E24 기존 획득 경로 | 추가 검증 필요 |

E15 및 E24는 현재 공개 현장 조사 Action 9개에
포함되지 않는다.

해당 사실만으로 기존 NPC 또는 기타 획득 경로가
정상 동작한다고 판정하지 않는다.

## 11. 결론

백엔드 조사 장소 매핑 및 실제 증거 획득 검증을 완료하였다.

프론트엔드 E21 위치 변경 및 병합 이후 브라우저 수준
통합 검증을 수행해야 한다.

## 최종 브라우저 검증 결과 (2026-12-01)

- 서버 위치 매핑 변경 완료.
- 현장 증거 9종 실제 UI 획득 성공.
- E21은 이전 프론트 안내데스크에서 획득됨.
- E21/E25 최종 위치 동기화는 프론트 반영 이후 재검증.
- E25는 E23 획득 이후 정상 획득.
- E15/E24 직접 HTTP 획득 검증 성공.
- E15/E24의 일반 UI 획득은 미검증.

이 절은 이전 검증 예정 상태를 갱신한다.

상세 결과: [브라우저 통합 테스트](04-browser-integration-results.md)
