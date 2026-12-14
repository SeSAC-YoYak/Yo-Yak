# DOS-01

> 원본: 노션 'DOS-01' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/doses/{doseRecordId}/correct
기능명: 지난 미복용 정정
담당자: jongil J
분류: 복용 기록
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | DOS-01 |
| 기능 | 지난 미복용 정정 |
| Method | POST |
| URL | `/api/v1/doses/{doseRecordId}/correct` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-020 오늘 - 지난 미복용 카드 |
| 호출 시점 | [먹었어요] / [못 먹었어요]를 누를 때 |
| 인증 | 필요 (본인 기록만) |
| 관련 요구사항 | REQ-022 |
| 설명 | 체크 없이 지나간 약(MISSED)을 TAKEN 또는 NOT_TAKEN으로 정정한다. 정정은 전날 기록까지 가능하다 (정책정의서 9번). 상담의 말로 정정도 확인 카드(CHT-04)를 거쳐 같은 서비스를 쓴다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| doseRecordId | Long | Y | 복용 기록 ID |

### Request Body

```json
{ "result": "TAKEN" }
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| result | String | Y | `TAKEN` (먹었어요) / `NOT_TAKEN` (못 먹었어요) |
| takenAt | String (datetime) | N | 먹은 시각. 없으면 회차 예정 시각으로 기록 |

### Response Body

```json
{
  "success": true,
  "message": "기록했어요.",
  "data": { "doseRecordId": 9001, "doseStatus": "TAKEN", "checkedVia": "PAST_CARD" }
}
```

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 정정 완료 | - | - |
| 400 Bad Request | result 값 오류 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 400 Bad Request | 그저께 이전 기록 | CORRECTION_PERIOD_EXPIRED | 전날 기록까지만 고칠 수 있어요. |
| 403 Forbidden | 다른 사용자의 기록 | FORBIDDEN | 접근 권한이 없습니다. |
| 404 Not Found | 없는 기록 | DOSE_NOT_FOUND | 약 정보를 찾을 수 없습니다. |
| 409 Conflict | 이미 같은 값으로 기록됨 | ALREADY_RECORDED | 이미 기록했어요. |
- 상태 전이는 정책정의서 3번 표를 따른다 (MISSED → TAKEN/NOT_TAKEN, TAKEN ↔ NOT_TAKEN).
