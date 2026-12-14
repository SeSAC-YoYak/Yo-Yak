# CHT-03

> 원본: 노션 'CHT-03' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/chat/sessions/{sessionId}/messages
기능명: 상담 내역 조회
담당자: 김규리
분류: 상담
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | CHT-03 |
| 기능 | 상담 내역 조회 |
| Method | GET |
| URL | `/api/v1/chat/sessions/{sessionId}/messages` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-030 상담 |
| 호출 시점 | 상담 화면에 다시 들어오거나 새로고침했을 때 |
| 인증 | 필요 (세션 주인만) |
| 관련 요구사항 | REQ-028 |
| 설명 | 세션의 메시지(마스킹된 텍스트)와 확인 카드 상태를 시간 순으로 돌려준다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Path Variable / Query Parameter

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| sessionId (path) | Long | Y | 상담 세션 ID |
| beforeId (query) | Long | N | 이 ID보다 이전 메시지 (더 보기) |
| limit (query) | Integer | N | 기본 30, 최대 100 |

### Response Body

```json
{
  "success": true,
  "message": "조회했어요.",
  "data": {
    "sessionId": 120,
    "topic": "RECORD_DOSE",
    "messages": [
      { "messageId": 3301, "role": "USER", "content": "점심 약 먹었어", "createdAt": "2026-12-21T13:20:00+09:00" },
      {
        "messageId": 3302,
        "role": "ASSISTANT",
        "responseType": "ACTION_CARD",
        "content": "점심 감기약을 먹은 것으로 기록할까요?",
        "sources": [],
        "action": { "actionId": 77, "actionType": "RECORD_DOSE", "actionStatus": "CONFIRMED" },
        "createdAt": "2026-12-21T13:20:03+09:00"
      }
    ],
    "hasMore": false
  }
}
```

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 | - | - |
| 403 Forbidden | 다른 사용자의 세션 | FORBIDDEN | 접근 권한이 없습니다. |
| 404 Not Found | 없거나 보관 기간이 지난 세션 | CHAT_SESSION_NOT_FOUND | 상담을 다시 시작해 주세요. |
