# ONB-02

> 원본: 노션 'ONB-02' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: PUT
URL: /api/v1/me/meal-times
기능명: 식사·취침 시간 저장
담당자: jongil J
분류: 온보딩
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | ONB-02 |
| 기능 | 식사·취침 시간 저장 (온보딩 2/3) |
| Method | PUT |
| URL | `/api/v1/me/meal-times` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-003 식사·취침 시간, SCR-070 설정 |
| 호출 시점 | [다음]을 누를 때 |
| 인증 | 필요 |
| 관련 요구사항 | REQ-004, REQ-070 |
| 설명 | 알림 시각 계산에 쓸 아침·점심·저녁·취침 시간을 저장한다. 설정(SCR-070)의 식사·취침 시간 변경도 이 API로 저장한다 (REQ-070, 12/9 결정). 온보딩을 마친 뒤 바꾸면 바로 알림을 다시 잡는다: 오늘 아직 첫 알림 전인 회차와 내일 이후 회차를 새 시각으로 다시 만들고, 이미 알림이 시작된 회차는 그대로 둔다 (ALM-03). |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Request Body

```json
{
  "breakfastTime": "08:00",
  "lunchTime": "12:30",
  "dinnerTime": "18:30",
  "bedTime": "22:00"
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| breakfastTime | String (HH:mm) | Y | 아침 (화면 기본값 08:00) |
| lunchTime | String (HH:mm) | Y | 점심 (12:30) |
| dinnerTime | String (HH:mm) | Y | 저녁 (18:30) |
| bedTime | String (HH:mm) | Y | 취침 (22:00) |

### Response Body

```json
{
  "success": true,
  "message": "저장했어요.",
  "data": { "onboardingStep": 2, "regeneratedSlotCount": 0 }
}
```

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 저장 성공 | - | - |
| 400 Bad Request | 시간 형식 오류·누락 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 401 Unauthorized | 토큰 없음·불일치 | DEVICE_TOKEN_INVALID | 처음부터 다시 시작해 주세요. |

### 확인 필요

- 아침 < 점심 < 저녁 < 취침 순서를 서버에서 검사할지.
