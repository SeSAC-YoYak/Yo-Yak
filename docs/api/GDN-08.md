# GDN-08

> 원본: 노션 'GDN-08' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/guardian/records/{date}
기능명: 복약자 날짜별 약 복용 상세 조회
담당자: 김성은
분류: 보호자
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | GDN-08 |
| 기능 | 복약자 날짜별 약 복용 상세 조회 |
| Method | GET |
| URL | `/api/v1/guardian/records/{date}` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-061 복약자 날짜 상세 (보호자) |
| 호출 시점 | SCR-060 주간 복용률에서 요일을 누를 때, SCR-061에서 이전·다음 요일로 넘길 때 |
| 인증 | 필요 (연결된 보호자만, 서버에서 CONNECTED 확인) |
| 관련 요구사항 | REQ-061 / NFR-003 |
| 설명 | 연결된 복약자의 그날 약 복용을 회차별로 돌려준다. 이번 주(일요일~토요일) 날짜만 조회할 수 있다. 영양제만 있는 회차, 식사 여부, 상담 내역, 보호자 알림 기록은 돌려주지 않는다. 계산 기준은 GDN-06 주간 복용률과 같다 (정책정의서 6·7번, 12/9 결정). |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 보호자의 기기 토큰 |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| date | String (yyyy-MM-dd) | Y | 조회할 날짜. 이번 주 일요일~토요일 안이어야 한다 (Asia/Seoul 기준) |

### Response Body

```json
{
  "success": true,
  "message": "조회했어요.",
  "data": {
    "patient": { "patientId": 3, "name": "김순자" },
    "date": "2026-12-20",
    "dayOfWeek": "SUN",
    "isToday": false,
    "isFuture": false,
    "summary": { "taken": 2, "elapsed": 3, "scheduled": 3, "remaining": 0 },
    "prevDate": null,
    "nextDate": "2026-12-21",
    "slots": [
      {
        "slotType": "BREAKFAST",
        "scheduledAt": "2026-12-20T08:30:00+09:00",
        "medications": ["혈압·당뇨약 (암로디핀정 · 메트포르민정)"],
        "status": "TAKEN",
        "takenAt": "2026-12-20T08:41:00+09:00",
        "recordedVia": "ALARM",
        "takenAfterMissed": false
      },
      {
        "slotType": "LUNCH",
        "scheduledAt": "2026-12-20T13:00:00+09:00",
        "medications": ["훼스탈플러스정"],
        "status": "MISSED",
        "takenAt": null,
        "recordedVia": null,
        "takenAfterMissed": false
      }
    ]
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| summary | Object | Y | taken = TAKEN 회차 수, elapsed = 시간이 지난 회차 수, scheduled = 그날 전체 예정 회차 수, remaining = 아직 남은 알림 회차 수 (오늘만) |
| prevDate · nextDate | String (date) | N | 같은 주 안의 이전·다음 날. 일요일은 prevDate, 토요일은 nextDate가 null |
| slots[] | Object[] | Y | 약 회차만 (영양제만 있는 회차 제외). 시각 순 |
| slots[].medications | String[] | Y | 그 회차의 약. 처방약은 처방 이름 묶음 |
| slots[].status | String | Y | `SCHEDULED` (예정) / `REMINDING` (알림 중) / `TAKEN` (복용) / `MISSED` (체크 없음·미복용) / `NOT_TAKEN` (못 먹었어요) |
| slots[].recordedVia | String | N | `ALARM` (알림·체크리스트) / `TODAY` (오늘 화면) / `CHAT` (상담) / `CORRECTION` (지난 기록 정정) |
| slots[].takenAfterMissed | Boolean | Y | 미복용으로 기록된 뒤에 드신 경우 true (화면의 '늦게 복용') |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 | - | - |
| 400 Bad Request | 이번 주(일~토)가 아닌 날짜, 날짜 형식 오류 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 403 Forbidden | 보호자로 연결되지 않음 | GUARDIAN_NOT_CONNECTED | 접근 권한이 없습니다. |
| 401 Unauthorized | 토큰 없음·불일치 | DEVICE_TOKEN_INVALID | 처음부터 다시 시작해 주세요. |
