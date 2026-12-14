# GDN-06

> 원본: 노션 'GDN-06' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/guardian/dashboard
기능명: 가족 복약 현황 조회
담당자: 김성은
분류: 보호자
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | GDN-06 |
| 기능 | ○○ 님 복약 현황 조회 |
| Method | GET |
| URL | `/api/v1/guardian/dashboard` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-060 ○○ 님 복약 현황 (○○은 복약자 이름) |
| 호출 시점 | 기록 탭 버튼이나 보호자 알림을 눌러 들어올 때, 알림 한 번 더 후 새로고침 |
| 인증 | 필요 (연결된 보호자만, 서버에서 CONNECTED 확인) |
| 관련 요구사항 | REQ-058, REQ-060, REQ-061 / NFR-003 |
| 설명 | 연결된 복약자의 지금 복용 상태 카드, 이번 주(일~토) 약 복용률과 요일별 복용 횟수(영양제 제외), 건강 정보(알레르기·질환·수술 이력), 약 목록을 돌려준다. 임신·수유 여부와 상담은 돌려주지 않는다. 요일별 회차 상세는 GDN-08로 따로 조회한다 (정책정의서 6·7번, 12/9 결정). |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 보호자의 기기 토큰 |

### Response Body

```json
{
  "success": true,
  "message": "조회했어요.",
  "data": {
    "patient": { "patientId": 3, "name": "김순자", "phone": "010-1234-5678" },
    "statusCard": {
      "status": "MISSED",
      "slotId": 88,
      "slotType": "LUNCH",
      "scheduledAt": "2026-12-21T13:00:00+09:00",
      "alarmStep": 4,
      "uncheckedMedications": ["△△정"],
      "message": "점심 약을 못 드셨어요 · 3번 다시 알렸는데 답이 없어요",
      "canNudge": true,
      "lastNudgedAt": null
    },
    "weeklyAdherence": {
      "weekStart": "2026-12-20",
      "weekEnd": "2026-12-26",
      "rate": 0.8,
      "taken": 4,
      "total": 5,
      "days": [
        { "date": "2026-12-20", "dayOfWeek": "SUN", "taken": 3, "elapsed": 3, "scheduled": 3, "hasMissed": false, "isToday": false, "isFuture": false },
        { "date": "2026-12-21", "dayOfWeek": "MON", "taken": 1, "elapsed": 2, "scheduled": 3, "hasMissed": true, "isToday": true, "isFuture": false },
        { "date": "2026-12-22", "dayOfWeek": "TUE", "taken": 0, "elapsed": 0, "scheduled": 3, "hasMissed": false, "isToday": false, "isFuture": true }
      ]
    },
    "health": {
      "drugAllergies": ["페니실린"],
      "foodAllergies": ["조개류"],
      "diseases": ["고혈압", "당뇨병"],
      "surgeries": [{ "surgeryName": "백내장 수술", "surgeryDate": "2023-05-10" }]
    },
    "medications": [
      { "medicationId": 31, "displayName": "○○정", "medicationType": "PRESCRIPTION", "prescriptionName": "감기약", "doseText": "1회 1정 · 하루 3번", "isRegisteredByGuardian": false }
    ]
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| [patient.phone](http://patient.phone) | String | N | 없으면 [전화하기] 대신 "휴대폰 번호가 등록되지 않았어요" |
| statusCard.status | String | Y | `NEXT_ALARM` (다음 알림) / `CHECKING` (확인 중) / `UNCHECKED_30M` (30분 미확인) / `MISSED` (미복용) / `TAKEN` (드셨어요, 미복용 뒤 드신 경우 포함) / `NONE` |
| statusCard.uncheckedMedications | String[] | Y | 일부만 드셨으면 남은 약만 |
| statusCard.canNudge | Boolean | Y | UNCHECKED_30M·MISSED일 때 true → [알림 한 번 더] |
| weeklyAdherence | Object | Y | 이번 주(일요일~토요일, 7일 고정) 약 복용률 = TAKEN ÷ 예정 (시간이 지난 회차만, 영양제 제외, 12/9 결정). taken·total은 "지금까지 예정 total회 중 taken회 복용"에 쓴다 |
| weeklyAdherence.weekStart · weekEnd | String (date) | Y | 이번 주 일요일과 토요일 (Asia/Seoul 기준) |
| weeklyAdherence.days[] | Object[] | Y | 일~토 순서로 항상 7개. 요일 칸(세로 막대와 N/3)에 쓴다 |
| days[].taken | Integer | Y | 그날 TAKEN인 회차 수 (회차 = 같은 시각에 먹는 약 묶음, 영양제만 있는 회차 제외) |
| days[].elapsed | Integer | Y | 그날 시간이 지난 회차 수 (복용률 분모) |
| days[].scheduled | Integer | Y | 그날 전체 예정 회차 수. 화면의 N/3에서 3 |
| days[].hasMissed | Boolean | Y | MISSED·NOT_TAKEN 회차가 있으면 true |
| days[].isToday · isFuture | Boolean | Y | 오늘 칸 강조, 아직 오지 않은 날은 '예정'으로 표시 |
| health | Object | Y | 알레르기·질환·수술 이력 (임신·수유 제외) |
| medications[] | Object[] | Y | ACTIVE 약 목록 (영양제 포함) |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 | - | - |
| 403 Forbidden | 보호자로 연결되지 않음 | GUARDIAN_NOT_CONNECTED | 접근 권한이 없습니다. |
| 401 Unauthorized | 토큰 없음·불일치 | DEVICE_TOKEN_INVALID | 처음부터 다시 시작해 주세요. |
