# GDN-01

> 원본: 노션 'GDN-01' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/me/invite-code
기능명: 내 초대 코드 조회
담당자: 김성은
분류: 보호자
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | GDN-01 |
| 기능 | 내 초대 코드 조회 |
| Method | GET |
| URL | `/api/v1/me/invite-code` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-072 보호자 연결 |
| 호출 시점 | 보호자 연결 화면에 들어갈 때 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-069 |
| 설명 | 보호자에게 알려줄 내 초대 코드를 돌려준다. 이번 범위에서는 시드로 만든 고정 코드를 쓰고, 새로 만들기는 GDN-02(Should)다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Response Body

```json
{
  "success": true,
  "message": "조회했어요.",
  "data": {
    "code": "MOM2026A",
    "isFixed": true,
    "expiresAt": null,
    "canShareWithGuardian": true
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| code | String | N | 초대 코드 (영문 대문자+숫자 8자). 없으면 null |
| isFixed | Boolean | Y | 시연용 고정 코드 여부 |
| expiresAt | String (datetime) | N | 고정 코드는 null |
| canShareWithGuardian | Boolean | Y | 보호자 공유 동의(GUARDIAN_SHARE) 여부. false면 "보호자 공유에 동의해야 연결할 수 있어요" |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 (코드 없으면 code null) | - | - |
| 401 Unauthorized | 토큰 없음·불일치 | DEVICE_TOKEN_INVALID | 처음부터 다시 시작해 주세요. |
