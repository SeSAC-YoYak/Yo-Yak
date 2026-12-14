# ONB-01

> 원본: 노션 'ONB-01' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/onboarding/consent
기능명: 동의·기본 정보 저장
담당자: jongil J
분류: 온보딩
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | ONB-01 |
| 기능 | 동의·기본 정보 저장 (온보딩 1/3) |
| Method | POST |
| URL | `/api/v1/onboarding/consent` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-002 동의·기본 정보 |
| 호출 시점 | DEV-01 직후 또는 기존 토큰으로 [동의하고 시작하기]를 누를 때 |
| 인증 | 필요 |
| 관련 요구사항 | REQ-002, REQ-003 |
| 설명 | 필수 동의 3개(이용약관, 개인정보, 민감정보)와 선택 동의(보호자 공유), 이름·생년월일을 저장한다. 다시 호출하면 값을 덮어쓴다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Request Body

```json
{
  "termsVersion": "v1",
  "consents": {
    "terms": true,
    "privacy": true,
    "sensitive": true,
    "guardianShare": true
  },
  "name": "김순자",
  "birthDate": "1954-03-02"
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| termsVersion | String | Y | 약관 버전 |
| consents.terms / privacy / sensitive | Boolean | Y | 필수 동의. 모두 true여야 함 |
| consents.guardianShare | Boolean | Y | [선택] 보호자와 복용·건강 정보 공유. false면 보호자 연결 불가 |
| name | String | Y | 이름 (1~50자) |
| birthDate | String (date) | Y | 생년월일. 오늘 이후 날짜 불가 |

### Response Body

```json
{
  "success": true,
  "message": "저장했어요.",
  "data": { "onboardingStep": 1 }
}
```

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 저장 성공 | - | - |
| 400 Bad Request | 필수 동의 누락 | CONSENT_REQUIRED | 필수 항목에 동의해 주세요. |
| 400 Bad Request | 이름·생년월일 누락·형식 오류 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 401 Unauthorized | 토큰 없음·불일치 | DEVICE_TOKEN_INVALID | 처음부터 다시 시작해 주세요. |
- 동의 이력은 `user_consent`에 항목별로 남긴다. 보호자 연결(GDN-03)은 복약자의 `GUARDIAN_SHARE` 동의를 확인한다.
