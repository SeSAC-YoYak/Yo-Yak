# SLT-02

> 원본: 노션 'SLT-02' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/slots/{slotId}/take
기능명: 복용 체크 (식사 여부 포함)
담당자: jongil J
분류: 알림
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | SLT-02 |
| 기능 | 복용 체크 (식사 여부 포함) |
| Method | POST |
| URL | `/api/v1/slots/{slotId}/take` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-022 복용 체크리스트, SCR-020 미복용 카드의 [지금 먹었어요] |
| 호출 시점 | [N개 먹었어요]를 누를 때 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-024, REQ-025, REQ-026, REQ-027 |
| 설명 | 체크한 약만 TAKEN으로 기록하고 식사 여부를 각 기록에 저장한다. 식후 약을 식사 체크 없이 체크해도 막지 않고 `meal_taken=false`로 기록한다. 체크하지 않은 약이 남으면 재알림이 계속되고, 모두 체크하면 회차의 다음 알림을 없앤다. 미복용(MISSED)이 된 뒤에도 오늘 회차는 이 API로 TAKEN 기록이 가능하다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| slotId | Long | Y | 복용 회차 ID |

### Request Body

```json
{
  "alarmId": 501,
  "mealTaken": false,
  "doseRecordIds": [9020, 9021]
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| alarmId | Long | N | 알림에서 들어왔으면 그 알림 ID. 응답 TAKE로 기록 |
| mealTaken | Boolean | Y | [식사했어요] 체크 여부 |
| doseRecordIds | Long[] | Y | 체크한 약의 복용 기록 ID. 처방 묶음은 묶음의 모든 ID를 보냄. 1개 이상 |

### Response Body

```json
{
  "success": true,
  "message": "기록했어요.",
  "data": {
    "takenCount": 2,
    "remainingCount": 1,
    "nextAlarmAt": "2026-12-21T13:15:00+09:00",
    "mealWarning": true,
    "alreadyRecordedIds": []
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| takenCount | Integer | Y | 이번에 TAKEN으로 기록한 개수 |
| remainingCount | Integer | Y | 이 회차에서 아직 체크 안 한 처방약·일반의약품 개수. 1 이상이면 "남은 약은 15분 뒤에 다시 알려드려요" |
| nextAlarmAt | String (datetime) | N | 다음 재알림 시각. 남은 약이 없으면 null |
| mealWarning | Boolean | Y | 식후 약을 식사 체크 없이 기록했으면 true (화면 경고는 체크 순간에 프론트에서 먼저 표시) |
| alreadyRecordedIds | Long[] | Y | 이미 TAKEN이라 그대로 둔 기록 |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 기록 완료 | - | - |
| 400 Bad Request | doseRecordIds 비었음, 다른 회차의 기록 포함 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 403 Forbidden | 다른 사용자의 회차 | FORBIDDEN | 접근 권한이 없습니다. |
| 404 Not Found | 없는 회차 | SLOT_NOT_FOUND | 약 정보를 찾을 수 없습니다. |
| 409 Conflict | 보낸 기록이 모두 이미 TAKEN | ALREADY_RECORDED | 이미 기록했어요. |
