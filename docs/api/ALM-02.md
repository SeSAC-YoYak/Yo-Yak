# ALM-02

> 원본: 노션 'ALM-02' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/alarms/{alarmId}/snooze
기능명: 복용 알림 미루기
담당자: jongil J
분류: 알림
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | ALM-02 |
| 기능 | 복용 알림 미루기 |
| Method | POST |
| URL | `/api/v1/alarms/{alarmId}/snooze` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-021 전체 화면 복용 알림, SCR-020 복용 알림 카드 |
| 호출 시점 | [미룰게요]를 누를 때 |
| 인증 | 필요 (알림 수신자만) |
| 관련 요구사항 | REQ-026 |
| 설명 | 알림에 SNOOZE 응답을 기록하고 다음 알림 시각을 돌려준다. 다음 알림 시각은 고정 규칙(첫 알림 + 15분·30분·60분)을 따르고, 미루기로 시각이 바뀌지는 않는다. [먹었어요]는 체크리스트(SLT-02)에서 `alarmId`와 함께 기록한다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| alarmId | Long | Y | 알림 ID |

### Request Body

없음

### Response Body

```json
{
  "success": true,
  "message": "14:00에 다시 알려드릴게요.",
  "data": {
    "alarmId": 502,
    "nextAlarmAt": "2026-12-21T14:00:00+09:00",
    "nextAlarmStep": 4
  }
}
```

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 미루기 완료 | - | - |
| 400 Bad Request | 마지막(4단계) 알림, DOSE가 아닌 알림 | SNOOZE_NOT_ALLOWED | 마지막 알림이라 더 미룰 수 없어요. |
| 403 Forbidden | 다른 사용자의 알림 | FORBIDDEN | 접근 권한이 없습니다. |
| 404 Not Found | 없는 알림 | ALARM_NOT_FOUND | 알림을 찾을 수 없어요. |
| 409 Conflict | 이미 응답한 알림 | ALREADY_RESPONDED | 이미 기록했어요. |
