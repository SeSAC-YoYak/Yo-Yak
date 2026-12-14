# DRW-05

> 원본: 노션 'DRW-05' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/medications/{medicationId}/restart
기능명: 지난 약 다시 먹기
담당자: 유지수
분류: 약 서랍
상태: 시작전
인증: 필

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | DRW-05 |
| 기능 | 지난 약 다시 먹기 |
| Method | POST |
| URL | `/api/v1/medications/{medicationId}/restart` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-040 지난 약 탭 [다시 먹기] → SCR-015 등록 전 확인 → SCR-016 복용 시간·기간 → 저장 |
| 호출 시점 | 복용 시간·기간 화면에서 [저장하기]를 누를 때 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-049 (Should), REQ-016 |
| 설명 | 기간이 끝났거나 중단한 약과 같은 약을 새 일정으로 다시 등록한다. [다시 먹기]를 누르면 복용 시간·기간 화면(SCR-016)부터 다시 고른다 (12/9 결정). 새로 등록하는 것과 같으므로 등록 전 확인(REG-07)을 거치고 MED-02와 같은 규칙(확인 토큰, 허가 용법 범위)을 검사한다. 예전 약 행은 그대로 두고 새 약 행을 만들어 지난 복용 기록을 보존한다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| medicationId | Long | Y | 다시 먹을 지난 약 ID (COMPLETED 또는 STOPPED) |

### Request Body

```json
{
  "safetyCheckToken": "eyJ0YXJnZXQiOjMs...",
  "doseAmount": 1,
  "doseUnit": "정",
  "dailyFrequency": 3,
  "durationType": "CUSTOM",
  "customDays": 3,
  "schedules": [
    { "timingType": "AFTER_MEAL", "slotType": "DINNER", "offsetMinutes": 30 }
  ]
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| safetyCheckToken | String | Y | REG-07에서 이 약으로 받은 확인 토큰 |
| doseAmount / doseUnit / dailyFrequency | Number / String / Integer | Y / Y / N | SCR-016에서 다시 고른 값. 일반의약품은 허가 용법 범위 안 |
| durationType / customDays | String / Integer | Y / N | 기간 5종 |
| schedules[] | Object[] | N | MED-01과 같은 구조. AS_NEEDED는 빈 배열 |

### Response Body

```json
{
  "success": true,
  "message": "다시 등록했어요.",
  "data": { "medicationId": 52, "restartedFromId": 31, "firstAlarmAt": "2027-01-05T19:00:00+09:00" }
}
```

- 품목기준코드·표시 이름·약 구분·처방 묶음은 예전 약에서 가져오고, 등록 경로(`registration_channel`)도 예전 값을 쓴다.

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 201 Created | 다시 등록 완료 | - | - |
| 400 Bad Request | 확인 토큰이 없거나 만료되었거나 약이 다름 | SAFETY_CHECK_REQUIRED | 등록 전 확인을 다시 해 주세요. |
| 400 Bad Request | 허가 용법 범위 초과 | DOSAGE_LIMIT_EXCEEDED | 허가된 용법을 넘었어요. 약사에게 먼저 확인해 주세요. |
| 400 Bad Request | 허가 용법 범위를 확인할 수 없는 일반의약품 | DOSAGE_LIMIT_UNAVAILABLE | 허가 용법을 확인하지 못해 등록할 수 없어요. 약사에게 확인해 주세요. |
| 403 Forbidden | 다른 사용자의 약 | FORBIDDEN | 접근 권한이 없습니다. |
| 404 Not Found | 없는 약 | MEDICATION_NOT_FOUND | 약 정보를 찾을 수 없습니다. |
| 409 Conflict | 아직 먹고 있는 약(ACTIVE)이거나 영양제 | NOT_PAST_MEDICATION | 지금 먹고 있는 약이에요. |
