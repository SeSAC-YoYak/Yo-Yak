# HLT-02

> 원본: 노션 'HLT-02' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: PUT
URL: /api/v1/me/health
기능명: 내 건강 정보 수정
담당자: 김성은
분류: 건강 정보
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | HLT-02 |
| 기능 | 내 건강 정보 수정 |
| Method | PUT |
| URL | `/api/v1/me/health` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-073 내 건강 정보 |
| 호출 시점 | 추가·수정 후 [저장]을 누를 때 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-065 |
| 설명 | 건강 정보를 통째로 바꾼다(보낸 목록이 저장된 목록이 됨). 최근 확인 시각(`health_checked_at`)을 갱신한다. 바뀐 값은 다음 등록 전 확인부터 반영된다. 요청 구조는 ONB-03의 `health`와 같다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Request Body

```json
{
  "drugAllergies": [{ "inputName": "페니실린", "ingredientCode": "D000123", "atcCode": "J01C" }],
  "foodAllergenCodes": ["OYSTER", "SOY"],
  "diseaseCodes": ["HYPERTENSION"],
  "surgeries": [{ "surgeryName": "백내장 수술", "surgeryDate": "2023-05-10" }],
  "isPregnant": false,
  "isLactating": false
}
```

필드 설명은 ONB-03 `health`와 같다.

### Response Body

HLT-01과 같은 구조로 저장된 값을 돌려준다.

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 저장 성공 | - | - |
| 400 Bad Request | 없는 질환·알레르기 코드, 미래 수술 일자 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 401 Unauthorized | 토큰 없음·불일치 | DEVICE_TOKEN_INVALID | 처음부터 다시 시작해 주세요. |

### 확인 필요

- 온보딩(ONB-03)과 저장 로직을 같은 서비스로 쓸지 (정종일과 맞춤).
