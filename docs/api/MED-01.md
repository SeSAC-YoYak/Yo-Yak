# MED-01

> 원본: 노션 'MED-01' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/medications/preview
기능명: 알림 미리보기
담당자: jongil J
분류: 약 등록
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | MED-01 |
| 기능 | 알림 미리보기 |
| Method | POST |
| URL | `/api/v1/medications/preview` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-012 약봉투 확인, SCR-016 복용 시간·기간 |
| 호출 시점 | 복용 시점·기간 선택을 바꿀 때 |
| 인증 | 필요 (본인 또는 연결된 보호자) |
| 관련 요구사항 | REQ-017, REQ-018, REQ-062 |
| 설명 | 등록 대상 계정의 식사·취침 시간으로 실제 알림 시각과 기간을 계산해 보여준다. 저장하지 않는다. 대신 등록이면 부모님 식사 시간 기준이다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Request Body

```json
{
  "targetUserId": null,
  "schedules": [
    { "timingType": "AFTER_MEAL", "slotType": "BREAKFAST", "offsetMinutes": 30 },
    { "timingType": "AFTER_MEAL", "slotType": "LUNCH", "offsetMinutes": 30 },
    { "timingType": "AFTER_MEAL", "slotType": "DINNER", "offsetMinutes": 30 }
  ],
  "durationType": "CUSTOM",
  "customDays": 3,
  "firstDoseSlot": "LUNCH"
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| targetUserId | Long | N | 대신 등록이면 부모님 ID. 없으면 본인 |
| schedules[] | Object[] | N | 복용 시점. AS_NEEDED면 빈 배열 |
| schedules[].timingType | String | Y | AFTER_MEAL / BEFORE_MEAL / BEDTIME |
| schedules[].slotType | String | Y | BREAKFAST / LUNCH / DINNER / BEDTIME |
| schedules[].offsetMinutes | Integer | Y | 0 / 30 / 60 |
| durationType | String | Y | TODAY / THREE_DAYS / CUSTOM / CONTINUOUS / AS_NEEDED |
| customDays | Integer | N | CUSTOM일 때 1~90 |
| firstDoseSlot | String | N | 처방약 첫 복용 시점 |

### Response Body

```json
{
  "success": true,
  "message": "이렇게 알려드릴게요.",
  "data": {
    "alarmTimes": [
      { "slotType": "BREAKFAST", "alarmTime": "08:30" },
      { "slotType": "LUNCH", "alarmTime": "13:00" },
      { "slotType": "DINNER", "alarmTime": "19:00" }
    ],
    "firstAlarmAt": "2026-12-21T13:00:00+09:00",
    "startDate": "2026-12-21",
    "endDate": "2026-12-23"
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| alarmTimes[] | Object[] | Y | 시간대별 알림 시각 (식사 시간 ± offset). AS_NEEDED면 빈 배열과 "알림 없이 서랍에 넣어둘게요" |
| firstAlarmAt | String (datetime) | N | 첫 알림 시각 |
| startDate / endDate | String (date) | Y / N | 기간. CONTINUOUS·AS_NEEDED는 endDate null |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 계산 완료 | - | - |
| 400 Bad Request | customDays 범위 밖, BEDTIME과 식사 시점 조합 오류 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 403 Forbidden | 연결되지 않은 계정을 targetUserId로 지정 | GUARDIAN_NOT_CONNECTED | 접근 권한이 없습니다. |
