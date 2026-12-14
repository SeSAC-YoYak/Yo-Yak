# CHT-05

> 원본: 노션 'CHT-05' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/chat/actions/{actionId}/reject
기능명: 확인 카드 거절
담당자: 김규리
분류: 상담
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | CHT-05 |
| 기능 | 확인 카드 거절 |
| Method | POST |
| URL | `/api/v1/chat/actions/{actionId}/reject` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-030 상담 - 확인 카드 [아니야] |
| 호출 시점 | 사용자가 [아니야]를 누를 때 |
| 인증 | 필요 (카드 주인만) |
| 관련 요구사항 | REQ-032~035 |
| 설명 | 카드를 REJECTED로 바꾸고 아무것도 저장하지 않는다. 다음 발화에서 상담이 다시 물어볼 수 있도록 거절 사실은 다음 CHT-06 요청의 `context.lastAction`으로 넘긴다 (12/14 결정). 만료된 카드도 같다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| actionId | Long | Y | 확인 카드 ID |

### Response Body

```json
{
  "success": true,
  "message": "저장하지 않았어요.",
  "data": { "actionId": 77, "actionStatus": "REJECTED" }
}
```

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 거절 처리 | - | - |
| 403 Forbidden | 다른 사용자의 카드 | FORBIDDEN | 접근 권한이 없습니다. |
| 404 Not Found | 없는 카드 | ACTION_NOT_FOUND | 내용을 찾을 수 없어요. |
| 409 Conflict | 이미 처리된 카드 | ACTION_ALREADY_DECIDED | 이미 처리했어요. |
