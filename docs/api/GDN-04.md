# GDN-04

> 원본: 노션 'GDN-04' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/guardian/links/me
기능명: 내 보호자 연결 상태 조회
담당자: 김성은
분류: 보호자
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | GDN-04 |
| 기능 | 내 보호자 연결 상태 조회 |
| Method | GET |
| URL | `/api/v1/guardian/links/me` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-072 보호자 연결, SCR-070 설정, SCR-050 복용 기록('가족 복약 현황' 버튼) |
| 호출 시점 | 해당 화면에 들어갈 때 |
| 인증 | 필요 |
| 관련 요구사항 | REQ-057, REQ-077 |
| 설명 | 내가 복약자로서 연결된 보호자와, 내가 보호자로서 연결된 복약자를 돌려준다. 한 사람이 양쪽 역할을 동시에 가질 수 있다. |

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
    "asPatient": { "linkId": 5, "guardianName": "김민수", "connectedAt": "2026-12-21T11:00:00+09:00" },
    "asGuardian": null
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| asPatient | Object | N | 내 보호자 (없으면 null) |
| asGuardian | Object | N | 내가 보호자인 복약자 `{ linkId, patientName, connectedAt }`. null이 아니면 기록 탭 하단 왼쪽에 '가족 복약 현황' 버튼 |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 | - | - |
| 401 Unauthorized | 토큰 없음·불일치 | DEVICE_TOKEN_INVALID | 처음부터 다시 시작해 주세요. |
