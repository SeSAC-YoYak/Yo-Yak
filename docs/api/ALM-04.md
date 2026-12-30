# ALM-04

> 원본: 노션 'ALM-04' 페이지 · 2026-12-30 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/alarms/{alarmId}/displayed
기능명: 알림 표시 확인 (전달 완료 기록)
담당자: 정종일
분류: 알림
상태: 작성완료
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | ALM-04 |
| 기능 | 알림 표시 확인 (전달 완료 기록) |
| Method | POST |
| URL | `/api/v1/alarms/{alarmId}/displayed` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-021 전체 화면 복용 알림, 보호자 알림 배너 |
| 호출 시점 | 앱이 ALM-01로 받은 알림을 화면에 띄운 직후 |
| 인증 | 필요 (알림 수신자만) |
| 관련 요구사항 | REQ-023, REQ-058, REQ-059 / NFR-009 |
| 설명 | 앱이 알림을 실제로 띄운 뒤 부르면 `alarm.delivered_at`에 처음 표시한 시각을 기록한다 (12/9 결정: 조회가 아니라 표시 후에 전달 완료). 조회 응답이 중간에 끊겨도 알림이 사라지지 않게 하려는 것이다. 여러 탭에서 같은 알림을 띄우면 첫 번째 기록만 남기고 나머지는 그대로 성공 처리한다. |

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
  "message": "기록했어요.",
  "data": {
    "alarmId": 502,
    "deliveredAt": "2026-12-21T13:30:04+09:00",
    "isFirstDisplay": true
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| deliveredAt | String (datetime) | Y | 처음 표시한 시각 |
| isFirstDisplay | Boolean | Y | 이번 호출이 첫 기록이면 true, 다른 탭에서 이미 기록했으면 false |

### 중복 방지 규칙 (12/9 결정)

- 한 탭 안에서는 같은 alarmId를 두 번 띄우지 않는다. 프론트 공통 폴링 훅이 띄운 alarmId를 기억해 걸러낸다.
- 여러 탭이 열려 있으면 모든 탭에 띄운다. 어느 탭에서든 응답(먹었어요 SLT-02 / 미룰게요 ALM-02)하면 다음 조회부터 모든 탭에서 빠진다.
- 이 API는 여러 번 불러도 결과가 같다 (첫 표시 시각만 남김).

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 기록 완료 (이미 기록돼 있어도 200) | - | - |
| 403 Forbidden | 다른 사용자의 알림 | FORBIDDEN | 접근 권한이 없습니다. |
| 404 Not Found | 없는 알림 | ALARM_NOT_FOUND | 알림을 찾을 수 없어요. |
