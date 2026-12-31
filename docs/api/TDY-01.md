# TDY-01

> 원본: 노션 'TDY-01' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/today
기능명: 오늘 화면 조회
담당자: jongil J
분류: 오늘
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | TDY-01 |
| 기능 | 오늘 화면 조회 |
| Method | GET |
| URL | `/api/v1/today` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-020 오늘 |
| 호출 시점 | 오늘 탭에 들어올 때, 복용 체크·정정 후 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-007, REQ-018, REQ-021, REQ-022 |
| 설명 | 오늘 남은 약 개수, 약·영양제 진행률(따로 계산), 지금 알림 중인 회차, 지난 미복용 약, 시간대별 일정, '필요할 때만' 약을 한 번에 돌려준다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Path Variable / Query Parameter

없음 (서버 시각 기준 오늘)

### Response Body

```json
{
  "success": true,
  "message": "조회했어요.",
  "data": {
    "date": "2026-12-21",
    "hasMedication": true,
    "remainingCount": 3,
    "progress": {
      "medication": { "taken": 2, "total": 5 },
      "supplement": { "taken": 1, "total": 3 }
    },
    "activeAlarm": {
      "alarmId": 501,
      "slotId": 88,
      "slotType": "LUNCH",
      "scheduledAt": "2026-12-21T13:00:00+09:00",
      "alarmStep": 2,
      "nextAlarmAt": "2026-12-21T13:30:00+09:00",
      "canSnooze": true,
      "slotState": "REMINDING"
    },
    "pastMissed": [
      {
        "doseRecordId": 9001,
        "slotDate": "2026-12-20",
        "slotType": "DINNER",
        "displayName": "감기약",
        "doseStatus": "MISSED"
      }
    ],
    "slots": [
      {
        "slotId": 87,
        "slotType": "BREAKFAST",
        "scheduledAt": "2026-12-21T08:30:00+09:00",
        "items": [
          {
            "doseRecordId": 9010,
            "medicationId": 31,
            "medicationType": "PRESCRIPTION",
            "displayName": "○○정",
            "prescriptionName": "감기약",
            "doseAmount": 1,
            "doseUnit": "정",
            "timingType": "AFTER_MEAL",
            "doseStatus": "TAKEN"
          }
        ]
      }
    ],
    "asNeededMedications": [
      { "medicationId": 36, "displayName": "△△정", "takenTodayCount": 0 }
    ],
    "endedToday": []
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| hasMedication | Boolean | Y | false면 빈 화면("약봉투 사진을 올려 첫 약을 등록하세요") |
| remainingCount | Integer | Y | 오늘 아직 TAKEN이 아닌 처방약·일반의약품 개수 |
| progress.medication / supplement | Object | Y | 약·영양제 진행률 (TAKEN / 오늘 첫 알림 시각이 지난 회차의 예정 개수, 12/9 결정: 시간이 지난 회차만) |
| activeAlarm | Object | N | 지금 알림 중이거나 다음 알림 예정이거나 미복용으로 기록된 회차 1개. 고르는 순서: ① 알림 중인 회차 → ② 예정 시각이 지난 가장 최근 회차가 미복용이면 그 회차 → ③ 다음 알림 예정 회차. 없거나 설정에서 알림을 껐으면 null |
| activeAlarm.alarmId | Long | N | [먹었어요]·[미룰게요]에 쓰는 지금 단계의 복용 알림 ID. 다음 알림 예정(UPCOMING)이거나, 이미 응답한(미룬) 알림이거나, 만들어진 알림이 없으면 null |
| activeAlarm.slotState | String | Y | `UPCOMING` (다음 알림) / `REMINDING` (알림 중·미룸) / `MISSED` (미복용 기록됨, [지금 먹었어요]) |
| activeAlarm.canSnooze | Boolean | Y | 마지막 알림(4단계)이면 false |
| pastMissed[] | Object[] | Y | 어제 시간대 중 체크 없이 지나간 약(MISSED)과, 카드에서 정정한 약(TAKEN·NOT_TAKEN). 정정한 약도 그날은 남아서 다시 바꿀 수 있음 (DOS-01, 12/9 결정) |
| slots[] | Object[] | Y | 오늘 시간대별 일정. 처방약은 prescriptionName으로 화면에서 묶음 |
| slots[].items[].doseStatus | String | Y | SCHEDULED / REMINDING / TAKEN / MISSED / NOT_TAKEN |
| asNeededMedications[] | Object[] | Y | '필요할 때만' 약. 먹은 것은 DOS-02로 기록 |
| endedToday[] | Object[] | Y | 오늘로 기간이 끝난 약 안내 (`{ medicationId, displayName }`) |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 | - | - |
| 401 Unauthorized | 토큰 없음·불일치 | DEVICE_TOKEN_INVALID | 처음부터 다시 시작해 주세요. |
- 중단(STOPPED)·기간 종료(COMPLETED) 약은 일정에서 뺀다. 식사 여부는 돌려주지 않는다.
