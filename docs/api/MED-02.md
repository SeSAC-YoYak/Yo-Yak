# MED-02

> 원본: 노션 'MED-02' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/medications
기능명: 약 등록
담당자: jongil J
분류: 약 등록
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | MED-02 |
| 기능 | 약 등록 |
| Method | POST |
| URL | `/api/v1/medications` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-016 복용 시간·기간 [저장하기] → SCR-017 등록 완료 |
| 호출 시점 | 등록 흐름의 마지막 저장. 상담의 대화로 등록은 확인 카드(CHT-04)가 같은 서비스를 부름 |
| 인증 | 필요 (본인 또는 연결된 보호자) |
| 관련 요구사항 | REQ-012, REQ-013, REQ-015, REQ-017, REQ-018, REQ-062 |
| 설명 | 처방 묶음(`prescription`), 내 약(`medication`), 복용 시간 규칙(`medication_schedule`)을 저장하고 오늘부터의 복용 회차와 기록을 만든다. 사용자가 확인·수정한 값만 받는다. 대신 등록이면 데이터는 부모님 계정에 들어가고 `registered_by_id`에 보호자를 남긴다. 성공하면 작성 중 등록(draftId)을 지운다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Request Body

```json
{
  "targetUserId": null,
  "registrationChannel": "ENVELOPE",
  "draftId": 7,
  "safetyCheckToken": "eyJ0YXJnZXQiOjMs...",
  "prescription": {
    "prescriptionName": "감기약",
    "dispensedDate": "2026-12-21"
  },
  "medications": [
    {
      "medicationType": "PRESCRIPTION",
      "itemSeq": "200000001",
      "displayName": "○○정",
      "recognizedName": "○○정5mg",
      "isNameCorrected": true,
      "doseAmount": 1,
      "doseUnit": "정",
      "dailyFrequency": 3,
      "totalDays": 3,
      "durationType": "CUSTOM",
      "customDays": 3,
      "firstDoseSlot": "LUNCH",
      "schedules": [
        { "timingType": "AFTER_MEAL", "slotType": "BREAKFAST", "offsetMinutes": 30 },
        { "timingType": "AFTER_MEAL", "slotType": "LUNCH", "offsetMinutes": 30 },
        { "timingType": "AFTER_MEAL", "slotType": "DINNER", "offsetMinutes": 30 }
      ]
    }
  ]
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| targetUserId | Long | N | 대신 등록이면 부모님 ID. 없으면 본인 |
| registrationChannel | String | Y | ENVELOPE / SEARCH / CHAT |
| draftId | Long | N | 작성 중 등록 ID. 성공 시 삭제 |
| safetyCheckToken | String | Y | REG-07이 발급한 확인 토큰. 서버는 토큰의 등록 대상·약 목록이 이번 요청(targetUserId, medications[].itemSeq)과 같은지, 만료(30분) 전인지 검사한다 (12/9 결정). |
| prescription | Object | N | 처방약일 때만. 처방 이름(필수), 조제일자 |
| medications[] | Object[] | Y | 1개 이상 |
| medications[].medicationType | String | Y | PRESCRIPTION / OTC (영양제 등록은 화면만이라 받지 않음) |
| medications[].itemSeq | String | Y | 품목기준코드. '확인 필요' 약은 없으므로 등록 불가 |
| medications[].doseAmount / doseUnit | Number / String | Y | 1회 복용량·단위 |
| medications[].dailyFrequency | Integer | N | 하루 횟수. AS_NEEDED는 null |
| medications[].durationType / customDays | String / Integer | Y / N | 기간. CUSTOM은 1~90일 |
| medications[].firstDoseSlot | String | N | 처방약 첫 복용 시점 |
| medications[].schedules[] | Object[] | N | MED-01과 같은 구조. AS_NEEDED는 빈 배열 |

### Response Body

```json
{
  "success": true,
  "message": "약을 등록했어요.",
  "data": {
    "targetUserId": 3,
    "prescriptionId": 12,
    "medicationIds": [31],
    "firstAlarmAt": "2026-12-21T13:00:00+09:00",
    "isProxyRegistration": false
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| prescriptionId | Long | N | 처방 묶음 ID |
| medicationIds | Long[] | Y | 등록된 약 ID |
| firstAlarmAt | String (datetime) | N | 첫 알림 시각 |
| isProxyRegistration | Boolean | Y | 대신 등록 여부. true면 등록 완료 화면에서 [어머니 화면으로] |

### 등록 규칙 (12/9 결정)

| 규칙 | 내용 |
| --- | --- |
| 확인한 약만 저장 | `safetyCheckToken`의 등록 대상·약 목록이 이번 요청과 같고 30분 안에 발급된 토큰일 때만 저장한다. 다르면 SAFETY_CHECK_REQUIRED |
| 확인 실패 | 안전 확인을 하지 못하면(AI 서버 오류) 토큰이 없으므로 등록할 수 없다 |
| 허가 용법 확인 불가 | 일반의약품인데 허가 용법 범위를 만들지 못한 약(DRG-02 `applied: null`)은 등록할 수 없다. DOSAGE_LIMIT_UNAVAILABLE |
| 같은 규칙을 쓰는 곳 | 보호자 대신 등록, 상담 등록(CHT-04 REGISTER_MEDICATION), 지난 약 다시 먹기(DRW-05) |

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 400 Bad Request | 확인 토큰이 없거나, 만료됐거나, 등록 대상·약 목록이 확인할 때와 다름 | SAFETY_CHECK_REQUIRED | 등록 전 확인을 다시 해 주세요. |
| 400 Bad Request | 일반의약품인데 허가 용법 범위를 확인할 수 없음 | DOSAGE_LIMIT_UNAVAILABLE | 허가 용법을 확인하지 못해 등록할 수 없어요. 약사에게 확인해 주세요. |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 201 Created | 등록 완료 | - | - |
| 400 Bad Request | itemSeq 없음 또는 DB에 없는 약 | DRUG_NOT_CONFIRMED | 의약품 정보에서 찾지 못했어요. 약사에게 확인해 주세요. |
| 400 Bad Request | medicationType이 OTC인데 품목이 전문의약품(`drug.etc_otc = ETC`) | DRUG_TYPE_MISMATCH | 일반의약품만 이름으로 등록할 수 있어요. |
| 400 Bad Request | 일반의약품 용량·횟수가 허가 용법 범위 밖 | DOSAGE_LIMIT_EXCEEDED | 허가된 용법을 넘었어요. 약사에게 먼저 확인해 주세요. |
| 400 Bad Request | 처방 이름 누락, customDays 범위 밖 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 403 Forbidden | 연결되지 않은 계정에 대신 등록 | GUARDIAN_NOT_CONNECTED | 접근 권한이 없습니다. |
- 허가 용법 범위는 DRG-02(`/ai/v1/drugs/{itemSeq}/dosage-limits`) 값으로 서버에서 다시 검사한다.

### 확인 필요

- `DRUG_NOT_CONFIRMED`, `SAFETY_CHECK_REQUIRED`, `DOSAGE_LIMIT_UNAVAILABLE` errorCode 추가.
- 등록 직후 오늘 회차를 몇 개 만들지: 첫 복용 시점 이전 시간대는 만들지 않는다.
