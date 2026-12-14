# HLT-04

> 원본: 노션 'HLT-04' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/procedures
기능명: 시술·수술 일정 등록
담당자: 김성은
분류: 건강 정보
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | HLT-04 |
| 기능 | 시술·수술 일정 등록 |
| Method | POST |
| URL | `/api/v1/procedures` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-074 시술·수술 일정 - [저장하기] |
| 호출 시점 | [저장하기]를 누를 때 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-066 |
| 설명 | 시술·수술 일정과 약별 멈춤 기간을 저장한다. "들은 대로만 기록해요. 앱이 멈출지 판단하지 않아요." 알림은 자동으로 멈추지 않는다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Request Body

```json
{
  "procedureType": "대장 내시경",
  "scheduledDate": "2027-01-05",
  "heldMedications": [
    { "medicationId": 32, "holdStartDate": "2026-12-29", "holdEndDate": "2027-01-05" }
  ]
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| procedureType | String | Y | 종류 (1~100자) |
| scheduledDate | String (date) | Y | 예정일 |
| heldMedications[] | Object[] | N | 약별 멈춤. 본인의 ACTIVE 약만 |
| heldMedications[].holdStartDate / holdEndDate | String (date) | Y | 멈춤 기간. 종료일 ≥ 시작일 |

### Response Body

```json
{
  "success": true,
  "message": "저장했어요.",
  "data": { "procedureId": 2 }
}
```

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 201 Created | 저장 완료 | - | - |
| 400 Bad Request | 필수값 누락, 멈춤 종료일이 시작일보다 앞섬 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 403 Forbidden | 다른 사용자의 약을 지정 | FORBIDDEN | 접근 권한이 없습니다. |

### 확인 필요

- 일정 수정·삭제 API가 필요한지 (화면 설계서에는 등록만 있음).
