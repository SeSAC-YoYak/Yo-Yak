# REC-02

> 원본: 노션 'REC-02' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/records/{date}
기능명: 날짜 상세 기록 조회
담당자: 김성은
분류: 복용 기록
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | REC-02 |
| 기능 | 날짜 상세 기록 조회 |
| Method | GET |
| URL | `/api/v1/records/{date}` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-051 날짜 상세 |
| 호출 시점 | 캘린더에서 날짜를 누를 때 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-055 |
| 설명 | 하루의 시간대별 약 복용 기록(약 개수, 복용 시각, 상태, 알림 경과·기록 방법)과 영양제 복용을 돌려준다. 식사 여부, 상담 내역, 보호자 알림 기록은 돌려주지 않는다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| date | String (YYYY-MM-DD) | Y | 조회 날짜 |

### Response Body

```json
{
  "success": true,
  "message": "조회했어요.",
  "data": {
    "date": "2026-12-08",
    "slots": [
      {
        "slotType": "LUNCH",
        "scheduledAt": "2026-12-08T13:00:00+09:00",
        "medicationCount": 3,
        "maxAlarmStep": 2,
        "items": [
          { "displayName": "감기약", "doseStatus": "TAKEN", "takenAt": "2026-12-08T13:17:00+09:00", "checkedVia": "CHECKLIST" },
          { "displayName": "△△정", "doseStatus": "MISSED", "takenAt": null, "checkedVia": null }
        ]
      }
    ],
    "supplements": [
      { "displayName": "○○ 오메가3", "doseStatus": "TAKEN", "takenAt": "2026-12-08T08:40:00+09:00", "takenCount": 1, "plannedCount": 1 },
      { "displayName": "○○ 칼슘", "doseStatus": "MISSED", "takenAt": "2026-12-08T08:40:00+09:00", "takenCount": 1, "plannedCount": 2 }
    ]
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| slots[].maxAlarmStep | Integer | Y | 몇 번째 알림까지 갔는지 (알림 경과 표시) |
| slots[].items[] | Object[] | Y | 처방약은 처방 이름 묶음, 일반의약품은 약별 |
| items[].checkedVia | String | N | CHECKLIST / PAST_CARD / CHAT / DRAWER / TODAY |
| supplements[] | Object[] | Y | 영양제 복용 |
| supplements[].doseStatus | String | Y | 하루 횟수를 다 먹으면 TAKEN, 아니면 지난 날 MISSED / 오늘 SCHEDULED |
| supplements[].takenAt | String | N | 그날 마지막으로 먹은 시각. 일부만 먹었어도 채움 |
| supplements[].takenCount | Integer | Y | 그날 먹은 횟수 (plannedCount까지) |
| supplements[].plannedCount | Integer | Y | 그날 먹을 횟수 (하루 횟수). 화면은 일부만 먹으면 "1/2 복용"으로 보여 준다 |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 (기록 없으면 빈 배열) | - | - |
| 400 Bad Request | 날짜 형식 오류 | INVALID_INPUT | 입력 값을 확인해 주세요. |
