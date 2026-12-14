# HLT-05

> 원본: 노션 'HLT-05' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/me/emergency-card
기능명: 응급 정보 카드 조회
담당자: 김성은
분류: 건강 정보
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | HLT-05 |
| 기능 | 응급 정보 카드 조회 |
| Method | GET |
| URL | `/api/v1/me/emergency-card` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-075 응급 정보 카드 |
| 호출 시점 | 응급 정보 카드를 열 때 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-064 |
| 설명 | 응급 상황에서 보여줄 이름·생년월일, 알레르기, 복용 중인 약·영양제, 질환, 보호자 연락처를 한 번에 돌려준다. |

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
    "name": "김순자",
    "birthDate": "1954-03-02",
    "allergies": ["페니실린", "조개류"],
    "medications": [{ "displayName": "○○정", "doseText": "1회 1정 · 하루 3번" }],
    "supplements": [{ "displayName": "○○ 오메가3" }],
    "diseases": ["고혈압", "당뇨병"],
    "guardian": { "name": "김민수", "phone": "010-9876-5432" }
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| allergies | String[] | Y | 약·식품 알레르기 이름 |
| medications / supplements | Object[] | Y | ACTIVE 약·영양제 |
| guardian | Object | N | 없으면 null → 보호자 칸 숨김. 보호자 번호 미등록이면 phone null |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 | - | - |
| 401 Unauthorized | 토큰 없음·불일치 | DEVICE_TOKEN_INVALID | 처음부터 다시 시작해 주세요. |
