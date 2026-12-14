# GDN-07

> 원본: 노션 'GDN-07' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/guardian/nudge
기능명: 알림 한 번 더
담당자: 김성은, jongil J
분류: 보호자
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | GDN-07 |
| 기능 | 알림 한 번 더 |
| Method | POST |
| URL | `/api/v1/guardian/nudge` |
| 서버 | 메인 서버 (화면·권한은 김성은, 알림 생성은 정종일 알림 서비스) |
| 사용 화면 | SCR-060 가족 복약 현황 - [알림 한 번 더] |
| 호출 시점 | 보호자가 버튼을 누를 때 |
| 인증 | 필요 (연결된 보호자만) |
| 관련 요구사항 | REQ-059 |
| 설명 | 부모님에게 NUDGE 알림을 만들어 부모님 앱의 30초 폴링(ALM-01)에서 전체 화면 복용 알림으로 뜨게 한다. 부모님 화면에는 "아드님이 점심 약 드셨는지 물어봐요"가 함께 나온다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 보호자의 기기 토큰 |
| Content-Type | application/json | Y |  |

### Request Body

```json
{ "slotId": 88 }
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| slotId | Long | Y | GDN-06 statusCard의 회차 ID |

### Response Body

```json
{
  "success": true,
  "message": "어머니께 알림을 보냈어요 · 답을 기다리는 중",
  "data": { "alarmId": 610, "deliverAt": "2026-12-21T14:20:00+09:00" }
}
```

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 201 Created | 알림 생성 | - | - |
| 403 Forbidden | 연결되지 않았거나 연결된 복약자의 회차가 아님 | GUARDIAN_NOT_CONNECTED | 접근 권한이 없습니다. |
| 404 Not Found | 없는 회차 | SLOT_NOT_FOUND | 약 정보를 찾을 수 없습니다. |
| 409 Conflict | 회차의 약을 모두 드셨음 | ALREADY_TAKEN | 이미 드셨어요. |
| 429 Too Many Requests | 같은 회차에 1분 안에 다시 보냄 | NUDGE_TOO_FREQUENT | 잠시 후 다시 보낼 수 있어요. |

### 확인 필요

- 연속 보내기 제한(1분)과 429 사용 여부 (코드 컨벤션 6.3에 429 없음, 정종일과 결정).
