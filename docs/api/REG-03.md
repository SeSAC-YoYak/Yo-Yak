# REG-03

> 원본: 노션 'REG-03' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: PUT
URL: /api/v1/registration-drafts
기능명: 작성 중 등록 저장
담당자: 유지수
분류: 약 등록
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | REG-03 |
| 기능 | 작성 중 등록 저장 |
| Method | PUT |
| URL | `/api/v1/registration-drafts` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-012~016 등록 흐름 |
| 호출 시점 | 화면을 넘길 때, 값을 바꿀 때(디바운스) |
| 인증 | 필요 |
| 관련 요구사항 | REQ-012 |
| 설명 | 등록 중인 내용(텍스트만)을 저장한다. 작성자와 등록 대상 계정 조합당 1건이라 있으면 덮어쓰고, 저장할 때마다 보관 만료를 지금부터 1시간으로 다시 잡는다 (12/9 결정). 서버는 아래 `draftJson` 형식의 version과 필수 필드를 검사한다. 이 데이터로는 일정·알림을 만들지 않는다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Request Body

```json
{
  "targetUserId": null,
  "draftSource": "ENVELOPE",
  "currentStep": "SCR-016",
  "draftJson": { "prescriptionName": "감기약", "medications": [] }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| targetUserId | Long | N | 대신 등록이면 부모님 ID |
| draftSource | String | Y | ENVELOPE / SEARCH |
| currentStep | String | Y | 이어서 할 화면 ID. SCR-012 / SCR-013 / SCR-014 / SCR-015 / SCR-016 중 하나 (모든 단계에서 이어서 하기) |
| draftJson | Object | Y | 작성 내용. 아래 '형식'(version 1)을 따름. 사진·이미지 데이터는 넣지 않음. 100KB 이하 |

### draftJson 형식 (version 1, 12/9 정함)

```json
{
  "version": 1,
  "envelope": {
    "dispensedDate": "2026-12-21",
    "prescriptionName": "감기약",
    "medications": [
      {
        "tempId": "m1",
        "recognizedName": "○○정5mg",
        "nameStatus": "CORRECTED",
        "nameConfirmed": true,
        "itemSeq": "200000001",
        "itemName": "○○정5밀리그램(○○염)",
        "doseAmount": 1,
        "doseUnit": "정",
        "dailyFrequency": 3,
        "totalDays": 3
      }
    ]
  },
  "search": null,
  "schedule": {
    "schedules": [
      { "timingType": "AFTER_MEAL", "slotType": "LUNCH", "offsetMinutes": 30 }
    ],
    "durationType": "CUSTOM",
    "customDays": 3,
    "firstDoseSlot": "LUNCH"
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| version | Integer | Y | 형식 버전 (지금은 1). 형식이 바뀌면 올림 |
| envelope | Object | 조건부 | draftSource가 ENVELOPE일 때. 조제일자, 처방 이름, 약 목록 (REG-01 인식 결과를 사용자가 고친 값) |
| envelope.medications[].nameConfirmed | Boolean | Y | '이름 고침' 약을 사용자가 [맞아요]로 확인했는지 |
| search | Object | 조건부 | draftSource가 SEARCH일 때. `{ itemSeq, itemName, doseAmount, doseUnit, dailyFrequency }` |
| schedule | Object | N | 복용 시간·기간 화면(SCR-016)까지 간 경우만. MED-01과 같은 구조 |
- 확인 토큰(`safetyCheckToken`)은 넣지 않는다. 이어서 할 때 등록 전 확인을 다시 한다.
- 텍스트는 인식 결과를 마스킹한 값만 넣는다 (환자 이름 칸 없음).

### Response Body

```json
{
  "success": true,
  "message": "저장했어요.",
  "data": { "draftId": 7, "expiresAt": "2026-12-21T11:20:00+09:00" }
}
```

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 저장 성공 | - | - |
| 400 Bad Request | draftJson 누락·용량 초과 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 403 Forbidden | 연결되지 않은 targetUserId | GUARDIAN_NOT_CONNECTED | 접근 권한이 없습니다. |
