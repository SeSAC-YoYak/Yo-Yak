# SLT-01

> 원본: 노션 'SLT-01' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/slots/{slotId}
기능명: 복용 체크리스트 조회
담당자: jongil J
분류: 알림
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | SLT-01 |
| 기능 | 복용 체크리스트 조회 |
| Method | GET |
| URL | `/api/v1/slots/{slotId}` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-022 복용 체크리스트 |
| 호출 시점 | 알림에서 [먹었어요]를 누르거나 오늘 화면에서 시간대를 누를 때 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-024, REQ-025 |
| 설명 | 한 회차(같은 시각에 먹는 약 묶음)의 체크 목록을 돌려준다. 처방약은 처방 이름으로 묶어 한 줄, 일반의약품·영양제는 한 줄씩이다. 식후·식전 안내에 쓸 복용 시점도 함께 준다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| slotId | Long | Y | 복용 회차 ID |

### Response Body

```json
{
  "success": true,
  "message": "조회했어요.",
  "data": {
    "slotId": 88,
    "slotType": "LUNCH",
    "scheduledAt": "2026-12-21T13:00:00+09:00",
    "alarmStep": 1,
    "hasAfterMeal": true,
    "hasBeforeMeal": false,
    "groups": [
      {
        "groupType": "PRESCRIPTION",
        "prescriptionId": 12,
        "prescriptionName": "감기약",
        "items": [
          { "doseRecordId": 9020, "displayName": "○○정", "doseAmount": 1, "doseUnit": "정", "timingType": "AFTER_MEAL", "doseStatus": "REMINDING" },
          { "doseRecordId": 9021, "displayName": "□□캡슐", "doseAmount": 1, "doseUnit": "캡슐", "timingType": "AFTER_MEAL", "doseStatus": "REMINDING" }
        ]
      },
      {
        "groupType": "OTC",
        "items": [
          { "doseRecordId": 9022, "displayName": "△△정", "doseAmount": 1, "doseUnit": "정", "timingType": "AFTER_MEAL", "doseStatus": "REMINDING" }
        ]
      },
      {
        "groupType": "SUPPLEMENT",
        "items": [
          { "doseRecordId": 9023, "displayName": "○○ 오메가3", "doseAmount": 1, "doseUnit": "캡슐", "timingType": "AFTER_MEAL", "doseStatus": "SCHEDULED" }
        ]
      }
    ]
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| alarmStep | Integer | Y | 현재 보낸 알림 단계 (0~4) |
| hasAfterMeal | Boolean | Y | 식후 약이 있으면 true → 식사 체크 없이 체크 시 경고 |
| hasBeforeMeal | Boolean | Y | true면 "식사 전에 드시는 약이에요" 안내 |
| groups[].groupType | String | Y | `PRESCRIPTION` (처방 이름 묶음, 한 번에 체크) / `OTC` / `SUPPLEMENT` (하나씩) |
| groups[].items[].timingType | String | Y | AFTER_MEAL / BEFORE_MEAL / BEDTIME |
| groups[].items[].doseStatus | String | Y | 복용 상태 |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 | - | - |
| 403 Forbidden | 다른 사용자의 회차 | FORBIDDEN | 접근 권한이 없습니다. |
| 404 Not Found | 없는 회차 | SLOT_NOT_FOUND | 약 정보를 찾을 수 없습니다. |
