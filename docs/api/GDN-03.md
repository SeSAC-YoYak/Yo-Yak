# GDN-03

> 원본: 노션 'GDN-03' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/guardian/links
기능명: 보호자 연결 (초대 코드 입력)
담당자: 김성은
분류: 보호자
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | GDN-03 |
| 기능 | 보호자 연결 (초대 코드 입력) |
| Method | POST |
| URL | `/api/v1/guardian/links` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-072 보호자 연결 - [연결하기] |
| 호출 시점 | 초대 코드를 입력하고 [연결하기]를 누를 때 |
| 인증 | 필요 (보호자가 될 사용자) |
| 관련 요구사항 | REQ-057 / NFR-003 |
| 설명 | 초대 코드의 주인(복약자)과 요청자(보호자)를 CONNECTED로 연결한다. 복약자와 보호자는 1:1이고, 복약자가 보호자 공유에 동의해야 한다. 연결되면 보호자 기록 탭에 '가족 복약 현황' 버튼이 생긴다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Request Body

```json
{ "inviteCode": "MOM2026A" }
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| inviteCode | String | Y | 초대 코드 (대소문자 구분 없이 비교) |

### Response Body

```json
{
  "success": true,
  "message": "연결했어요.",
  "data": {
    "linkId": 5,
    "patient": { "name": "김순자" },
    "connectedAt": "2026-12-21T11:00:00+09:00"
  }
}
```

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 201 Created | 연결 완료 | - | - |
| 400 Bad Request | 없거나 만료·폐기된 코드, 내 코드를 입력 | INVITE_CODE_INVALID | 초대 코드를 다시 확인해 주세요. |
| 403 Forbidden | 복약자가 보호자 공유에 동의하지 않음 | GUARDIAN_SHARE_NOT_AGREED | 상대방이 보호자 공유에 동의하지 않았어요. |
| 409 Conflict | 내가 이미 다른 사람의 보호자이거나, 복약자에게 이미 보호자가 있음 | GUARDIAN_ALREADY_CONNECTED | 이미 연결된 보호자가 있어요. 연결을 해제한 뒤 다시 시도해 주세요. |
- 1:1은 DB 부분 유니크 인덱스(CONNECTED 상태의 복약자·보호자 각각)로도 막는다.

### 확인 필요

- 동의 미동의 안내 문구는 정책정의서 8번에 없어서 새로 적었다. `GUARDIAN_SHARE_NOT_AGREED`, `GUARDIAN_ALREADY_CONNECTED` errorCode 추가.
