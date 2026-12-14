# GDN-05

> 원본: 노션 'GDN-05' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: DELETE
URL: /api/v1/guardian/links/{linkId}
기능명: 보호자 연결 해제
담당자: 김성은
분류: 보호자
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | GDN-05 |
| 기능 | 보호자 연결 해제 |
| Method | DELETE |
| URL | `/api/v1/guardian/links/{linkId}` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-072 보호자 연결 - [연결 해제] |
| 호출 시점 | [연결 해제]를 누를 때 |
| 인증 | 필요 (연결의 복약자 또는 보호자) |
| 관련 요구사항 | REQ-077 |
| 설명 | 연결을 DISCONNECTED로 바꾸고 해제 시각·해제한 사용자를 남긴다(행은 지우지 않음). 해제하면 보호자 기록 탭의 버튼이 사라지고 복약자 정보를 볼 수 없다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| linkId | Long | Y | 보호자 연결 ID |

### Response Body

```json
{
  "success": true,
  "message": "연결을 해제했어요.",
  "data": { "linkId": 5, "linkStatus": "DISCONNECTED", "disconnectedAt": "2026-12-28T09:00:00+09:00" }
}
```

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 해제 완료 | - | - |
| 403 Forbidden | 연결 당사자가 아님 | FORBIDDEN | 접근 권한이 없습니다. |
| 404 Not Found | 없는 연결 | LINK_NOT_FOUND | 연결 정보를 찾을 수 없어요. |
| 409 Conflict | 이미 해제된 연결 | ALREADY_DISCONNECTED | 이미 해제됐어요. |
