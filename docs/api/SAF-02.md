# SAF-02

> 원본: 노션 'SAF-02' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /ai/v1/drawer-warnings
기능명: 약 서랍 경고 요약
담당자: 한수민
분류: 안전 확인
상태: 시작전
인증: 서버 간

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | SAF-02 |
| 기능 | 약 서랍 경고 요약 |
| Method | POST |
| URL | `/ai/v1/drawer-warnings` |
| 서버 | AI 서버 (FastAPI) `routers/safety_check.py` |
| 호출 주체 | 메인 서버 (약 서랍, 유지수) |
| 사용 화면 | 내 약 서랍 - 경고 요약, 약 카드, 약 상세의 '함께 먹는 약 확인 결과' |
| 호출 시점 | 약 서랍 화면에 들어올 때 |
| 인증 | 서버 간 호출 |
| 관련 요구사항 | REQ-044, REQ-036, REQ-073 |
| 설명 | 지금 먹는 약 전체에서 같은 성분 겹침, 술과 함께 주의할 약, 병용금기 건수를 한 번에 계산한다. 약마다 해당하는 경고 종류도 함께 돌려줘 약 카드와 약 상세에서 쓴다. 저장하지 않고 호출할 때마다 계산한다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Internal-Api-Key | `{internalApiKey}` | Y | 서버 간 호출 키 |
| Content-Type | application/json | Y |  |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| 없음 | - | - | - |

### Query Parameter

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| 없음 | - | - | - |

### Request Body

```json
{
  "medications": [
    { "medicationId": 31, "itemSeq": "200000001" },
    { "medicationId": 32, "itemSeq": "200000002" },
    { "medicationId": 35, "itemSeq": "200000003" }
  ]
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| medications | Object[] | Y | 약 서랍의 ACTIVE 약 중 처방약·일반의약품. 영양제는 SUP-01 |
| medications[].medicationId | Long | Y | 내 약 ID. 응답을 약 카드에 붙이는 데만 씀 |
| medications[].itemSeq | String | Y | 품목기준코드 |

### Response Body

```json
{
  "success": true,
  "message": "확인을 마쳤어요.",
  "data": {
    "duplicateIngredient": {
      "count": 1,
      "groups": [
        {
          "ingredientName": "아세트아미노펜",
          "medications": [
            { "medicationId": 31, "itemName": "○○정" },
            { "medicationId": 35, "itemName": "○○콜드정" }
          ]
        }
      ]
    },
    "alcoholCaution": {
      "count": 2,
      "medications": [
        {
          "medicationId": 31,
          "itemName": "○○정",
          "sentence": "매일 세 잔 이상 정기적으로 술을 마시는 사람이 이 약을 복용해야 할 경우 반드시 의사 또는 약사와 상의한다.",
          "sourceName": "식약처 의약품개요정보(e약은요)"
        }
      ]
    },
    "contraindication": {
      "count": 0,
      "pairs": []
    },
    "byMedication": [
      { "medicationId": 31, "warningTypes": ["DUPLICATE_INGREDIENT", "ALCOHOL"], "uncheckedChecks": [] },
      { "medicationId": 32, "warningTypes": [], "uncheckedChecks": ["ALCOHOL"] },
      { "medicationId": 35, "warningTypes": ["DUPLICATE_INGREDIENT"], "uncheckedChecks": [] }
    ],
    "uncheckedItems": [],
    "uncheckedChecks": ["ALCOHOL"],
    "notice": "참고 정보예요. 최종 판단은 약사에게 확인하세요."
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| duplicateIngredient.count | Integer | Y | 겹치는 성분 개수 |
| duplicateIngredient.groups[] | Object[] | Y | 성분마다 그 성분이 든 약 목록 |
| alcoholCaution.count | Integer | Y | 술과 함께 주의할 약 개수 (경고 요약의 '약 개수와 이름') |
| alcoholCaution.medications[].sentence | String | Y | 주의사항 근거 문장 (`drug_caution` ALCOHOL) |
| alcoholCaution.medications[].sourceName | String | Y | 출처 이름 |
| contraindication.count | Integer | Y | 병용금기 쌍 개수 |
| contraindication.pairs[] | Object[] | Y | `{ medicationIdA, itemNameA, medicationIdB, itemNameB, reason, sourceName }` |
| byMedication[] | Object[] | Y | 약마다 해당 경고 종류. 약 카드 표시·약 상세 확인 결과용 |
| byMedication[].warningTypes | String[] | Y | `DUPLICATE_INGREDIENT` / `ALCOHOL` / `CONTRAINDICATION` |
| byMedication[].uncheckedChecks | String[] | Y | 이 약에서 모두 확인하지는 못한 항목 (`warningTypes` 값). 없으면 빈 배열. 약 상세(DRW-02)의 음주 주의에 씀 |
| uncheckedItems | Object[] | Y | 확인하지 못한 약 (`{ medicationId, itemSeq, reason }`). 약 이름을 안내할 때 쓰고, 미확인 여부는 `uncheckedChecks`로 판단 |
| uncheckedChecks | String[] | Y | 모두 확인하지는 못한 항목 (약별 `uncheckedChecks`를 모은 값). 없으면 빈 배열. 들어 있는 항목은 count가 0이어도 "없음"으로 표시하지 않음 |
| notice | String | Y | 공통 안내 문구 |
- 경고 요약은 약 사이의 관계만 본다. 알레르기·질환·연령·임부 확인은 등록할 때 SAF-01에서 한다.
- `uncheckedChecks`의 `DUPLICATE_INGREDIENT`: 약이 2개 이상이고, 성분 일부만 DUR 성분과 연결된 약이나 `uncheckedItems`에 든 약이 있을 때. 같은 성분이라도 한쪽이 DUR 성분과 연결되지 않으면 겹침을 찾지 못할 수 있다.
- `uncheckedChecks`의 `ALCOHOL`: 음주 주의 문장을 검수하지 않은 약이 있을 때. 지금은 `drug_caution`이 비어 있어 약이 1개 이상이면 항상 넣는다.
- `uncheckedChecks`의 `CONTRAINDICATION`: 성분 일부만 DUR 성분과 연결된 약이나 `uncheckedItems`에 든 약이 있을 때.
- 약별 `uncheckedChecks`의 `DUPLICATE_INGREDIENT`, `CONTRAINDICATION`은 그 조건에 해당하는 약에만 넣는다. 함께 먹는 다른 약도 영향을 받으므로 약 상세(DRW-02)의 '함께 먹는 약'은 전체 `uncheckedChecks`로 판단한다.
- `uncheckedItems[].reason`은 `DRUG_NOT_FOUND` / `NO_INGREDIENT_DATA`. DUR 성분과 하나도 연결되지 않은 약은 `NO_INGREDIENT_DATA`로 넣는다.
- `contraindication.pairs[].reason`은 원본에 사유가 없으면 null이다.

### Status Code

| 상태 코드 | 설명 |
| --- | --- |
| 200 OK | 확인 완료 (약이 0개면 count 0으로 응답) |
| 400 Bad Request | 요청 형식 오류 |
| 401 Unauthorized | 서버 간 키 없음·불일치 |
| 503 Service Unavailable | DB·Neo4j 연결 실패 |

### 예외 상황

| 상황 | 응답 코드 | errorCode | 처리 |
| --- | --- | --- | --- |
| itemSeq 형식 오류, medicationId 누락 | 400 | INVALID_INPUT | 요청 확인 |
| DB에 없는 약, 성분 정보가 없는 약, DUR 성분과 하나도 연결되지 않은 약, 연결을 확정하지 못해 보류한 성분이 든 약 | 200 | - | `uncheckedItems`와 `uncheckedChecks`에 넣고 나머지는 정상 계산 |
| Neo4j·DB 연결 실패 | 503 | AI_UNAVAILABLE | 약 서랍은 목록만 보여주고 경고 요약 자리에 "잠시 후 다시 시도해 주세요." |

### 확인 필요

- 약 서랍 화면에서 경고 요약을 매번 부를지, 약을 등록·중단할 때만 다시 계산할지 (유지수).
