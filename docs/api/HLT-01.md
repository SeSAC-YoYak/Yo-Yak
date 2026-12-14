# HLT-01

> 원본: 노션 'HLT-01' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/me/health
기능명: 내 건강 정보 조회
담당자: 김성은
분류: 건강 정보
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | HLT-01 |
| 기능 | 내 건강 정보 조회 |
| Method | GET |
| URL | `/api/v1/me/health` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-073 내 건강 정보 |
| 호출 시점 | 내 건강 정보 화면에 들어갈 때 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-064 |
| 설명 | 알레르기(약·식품), 질환, 수술 이력, 임신·수유 여부, 최근 확인 시각과 "보호자 ○○ 님에게도 보여요" 안내에 쓸 보호자 이름을 돌려준다. |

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
    "drugAllergies": [{ "allergyId": 1, "inputName": "페니실린", "ingredientCode": "D000123", "atcCode": "J01C" }],
    "foodAllergies": [{ "allergyId": 2, "allergenGroupCode": "OYSTER", "name": "굴" }],
    "diseases": [{ "diseaseCode": "HYPERTENSION", "name": "고혈압" }],
    "surgeries": [{ "surgeryId": 4, "surgeryName": "백내장 수술", "surgeryDate": "2023-05-10" }],
    "isPregnant": false,
    "isLactating": false,
    "healthCheckedAt": "2026-12-14T10:05:00+09:00",
    "guardianName": "김민수"
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| drugAllergies / foodAllergies | Object[] | Y | 약·식품 알레르기 |
| diseases | Object[] | Y | 온보딩 칩 질환만 (직접 입력 없음, 12/11) |
| surgeries | Object[] | Y | 수술 이력 |
| isPregnant / isLactating | Boolean | N | 미입력 null |
| healthCheckedAt | String (datetime) | N | 최근 확인 기록 |
| guardianName | String | N | 연결된 보호자 이름. 없으면 null |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 | - | - |
| 401 Unauthorized | 토큰 없음·불일치 | DEVICE_TOKEN_INVALID | 처음부터 다시 시작해 주세요. |
- 건강 정보는 로그에 남기지 않는다.
