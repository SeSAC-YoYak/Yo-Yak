# ONB-03

> 원본: 노션 'ONB-03' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/onboarding/complete
기능명: 건강 정보 저장·온보딩 완료
담당자: jongil J
분류: 온보딩
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | ONB-03 |
| 기능 | 건강 정보 저장·온보딩 완료 (온보딩 3/3) |
| Method | POST |
| URL | `/api/v1/onboarding/complete` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-004 건강 정보 |
| 호출 시점 | [시작하기] 또는 [건너뛰기]를 누를 때 |
| 인증 | 필요 |
| 관련 요구사항 | REQ-005, REQ-006, REQ-007 |
| 설명 | 약·식품 알레르기, 질환, 수술 이력, 임신·수유 여부를 저장하고 온보딩을 끝낸다(`onboarded_at`). 모두 선택이고 건너뛸 수 있다. 온보딩 이후 수정은 HLT-02(김성은)를 쓴다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Request Body

```json
{
  "skipped": false,
  "health": {
    "drugAllergies": [
      { "inputName": "페니실린", "ingredientCode": "D000123", "atcCode": "J01C" }
    ],
    "foodAllergenCodes": ["OYSTER"],
    "diseaseCodes": ["HYPERTENSION", "DIABETES"],
    "surgeries": [{ "surgeryName": "백내장 수술", "surgeryDate": "2023-05-10" }],
    "isPregnant": false,
    "isLactating": false
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| skipped | Boolean | Y | true면 health를 무시하고 온보딩만 끝냄 |
| health.drugAllergies[] | Object[] | N | 약 알레르기. 칩 4개 중에서만 고르고 칩 이름과 코드를 함께 보낸다 (직접 입력 없음, 12/11). 칩 → 코드는 `data/mapping/tables/allergy_chips.csv` |
| health.foodAllergenCodes | String[] | N | 식품 알레르기 분류 코드 (`allergen_group.code`) |
| health.diseaseCodes | String[] | N | 질환 코드 (칩 16개 중에서만, 직접 입력 없음, 12/11) |
| health.surgeries[] | Object[] | N | 수술명, 수술 일자(모르면 null) |
| health.isPregnant / isLactating | Boolean | N | 미입력은 null. 보호자에게 보이지 않음 |

### Response Body

```json
{
  "success": true,
  "message": "준비가 끝났어요.",
  "data": {
    "onboardedAt": "2026-12-14T10:05:00+09:00",
    "hasMedication": false
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| onboardedAt | String (datetime) | Y | 온보딩 완료 시각 |
| hasMedication | Boolean | Y | false면 오늘 화면에 첫 약 등록 안내 |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 완료 | - | - |
| 400 Bad Request | 없는 질환·알레르기 코드, 미래 수술 일자 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 409 Conflict | 1·2단계를 끝내지 않음 (`onboardingStep` < 2) | ONBOARDING_STEP_INVALID | 처음부터 다시 시작해 주세요. |
| 401 Unauthorized | 토큰 없음·불일치 | DEVICE_TOKEN_INVALID | 처음부터 다시 시작해 주세요. |

### 확인 필요

- (12/11 결정) `ONBOARDING_STEP_INVALID`를 공통 errorCode에 추가했다 (Git 규칙/코드 컨벤션 8.1).
