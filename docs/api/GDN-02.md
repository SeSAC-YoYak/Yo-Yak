# GDN-02

> 원본: 노션 'GDN-02' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/me/invite-code
기능명: 초대 코드 새로 만들기
담당자: 김성은
분류: 보호자
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | GDN-02 |
| 기능 | 초대 코드 새로 만들기 |
| Method | POST |
| URL | `/api/v1/me/invite-code` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-072 보호자 연결 - [새로 만들기] |
| 호출 시점 | [새로 만들기]를 누를 때 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-069 (생성은 Should) |
| 설명 | 새 초대 코드를 만들고 기존 코드는 폐기(`revoked_at`)한다. 6주차 Should 점검(1/4) 후 진행한다. 이미 연결된 보호자는 영향을 받지 않는다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Response Body

```json
{
  "success": true,
  "message": "새 초대 코드를 만들었어요.",
  "data": { "code": "K7Q2M9XA", "isFixed": false, "expiresAt": "2026-12-28T13:00:00+09:00" }
}
```

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 201 Created | 생성 완료 | - | - |
| 401 Unauthorized | 토큰 없음·불일치 | DEVICE_TOKEN_INVALID | 처음부터 다시 시작해 주세요. |

### 확인 필요

- 코드 유효 기간 (예: 7일).
