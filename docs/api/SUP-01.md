# SUP-01

> 원본: 노션 'SUP-01' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /ai/v1/supplements/check
기능명: 영양제 탭 확인
담당자: 한수민
분류: 영양제
상태: 시작전
인증: 서버 간

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | SUP-01 |
| 기능 | 영양제 탭 확인 (하루 성분 합계, 영양제와 약 주의, 원재료 알레르기) |
| Method | POST |
| URL | `/ai/v1/supplements/check` |
| 서버 | AI 서버 (FastAPI) `routers/supplements.py` |
| 호출 주체 | 메인 서버 (약 서랍 영양제 탭, 유지수) |
| 사용 화면 | 내 약 서랍 - 영양제 탭 |
| 호출 시점 | 영양제 탭을 열 때 |
| 인증 | 서버 간 호출 |
| 관련 요구사항 | REQ-046, REQ-047, REQ-048 |
| 설명 | 먹는 영양제(시드 데이터)의 같은 성분 함량을 더해 기준과 비교하고, 영양제 원료 주의사항의 약 계열에 먹는 약이 해당하는지, 원재료가 등록된 식품 알레르기에 해당하는지를 한 번에 확인한다. 저장하지 않고 호출할 때마다 계산한다. |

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
  "supplements": [
    { "medicationId": 41, "reportNo": "2004001500000", "dailyServings": 1 },
    { "medicationId": 42, "reportNo": "2004001500001", "dailyServings": 1 }
  ],
  "currentItemSeqs": ["200000001", "200000002"],
  "foodAllergenCodes": ["OYSTER"],
  "checks": ["NUTRIENT_TOTAL", "DRUG_CAUTION", "RAW_MATERIAL_ALLERGY"]
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| supplements | Object[] | Y | 약 서랍의 ACTIVE 영양제 |
| supplements[].medicationId | Long | Y | 내 약 ID |
| supplements[].reportNo | String | Y | 품목보고번호 (`supplement.report_no`) |
| supplements[].dailyServings | Number | N | 하루 섭취 횟수 배수. 기본 1 |
| currentItemSeqs | String[] | N | 먹는 약(처방약·일반의약품). 영양제-약 주의에 씀 |
| foodAllergenCodes | String[] | N | 등록된 식품 알레르기 분류 코드 (`allergen_group.code`) |
| checks | String[] | N | `NUTRIENT_TOTAL` / `DRUG_CAUTION` / `RAW_MATERIAL_ALLERGY`. 없으면 전체 |

### Response Body

```json
{
  "success": true,
  "message": "확인을 마쳤어요.",
  "data": {
    "nutrientTotals": [
      {
        "nutrientName": "비타민D",
        "totalAmount": 125,
        "unit": "µg",
        "limitType": "KDRI_UL",
        "limitValue": 100,
        "isOver": true,
        "statusText": "상한섭취량을 넘었어요",
        "limitSource": "한국인 영양소 섭취기준",
        "contributions": [
          { "medicationId": 41, "productName": "○○ 멀티비타민", "amount": 25 },
          { "medicationId": 42, "productName": "○○ 비타민D", "amount": 100 }
        ]
      }
    ],
    "drugCautions": [
      {
        "medicationId": 42,
        "productName": "○○ 오메가3",
        "rawMaterialName": "EPA 및 DHA 함유 유지",
        "cautionText": "항응고제 복용 시 전문가와 상담할 것",
        "drugClassName": "항응고제",
        "matchedDrugs": [{ "itemSeq": "200000002", "itemName": "△△정", "atcCode": "B01AC06" }],
        "message": "주의 문구가 있어요, 약사에게 확인하세요.",
        "sourceName": "식품안전나라 건강기능식품 원료별 섭취 주의사항"
      }
    ],
    "rawMaterialAllergies": [
      {
        "medicationId": 41,
        "productName": "○○ 칼슘",
        "rawMaterialName": "패각칼슘",
        "allergenGroupCode": "OYSTER",
        "allergenGroupName": "굴",
        "message": "등록한 식품 알레르기(굴)와 관련된 원재료가 있어요. 약사에게 확인하세요."
      }
    ],
    "unparsedProducts": [],
    "notice": "참고 정보예요. 최종 판단은 약사에게 확인하세요."
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| nutrientTotals[] | Object[] | Y | 성분마다 하루 합계. 두 제품 이상에 있거나 기준을 넘는 성분 |
| nutrientTotals[].totalAmount | Number | Y | 단위 정규화 후 합계 |
| nutrientTotals[].unit | String | Y | 계산 단위 |
| nutrientTotals[].limitType | String | Y | `KDRI_UL` (상한섭취량) / `REFERENCE_MAX` (기준 섭취량) / `NONE` |
| nutrientTotals[].limitValue | Number | N | 기준값 |
| nutrientTotals[].isOver | Boolean | Y | 기준 초과 여부 |
| nutrientTotals[].statusText | String | Y | `KDRI_UL` 초과: "상한섭취량을 넘었어요" / `REFERENCE_MAX` 초과: "기준 섭취량을 넘었어요" / 기준 안: "기준 안이에요" / `NONE`: "비교할 기준이 없어요" |
| nutrientTotals[].contributions[] | Object[] | Y | 제품별 함량 |
| drugCautions[] | Object[] | Y | 원료 주의 문구의 약 계열(ATC)에 먹는 약이 해당하는 경우. 없으면 빈 배열 → 화면 "확인된 정보가 없어요" |
| drugCautions[].matchedDrugs[] | Object[] | Y | 해당하는 먹는 약 |
| rawMaterialAllergies[] | Object[] | Y | 원재료→알레르기 매핑표로 찾은 경우 |
| unparsedProducts[] | Object[] | Y | 함량을 파싱하지 못한 제품 (`{ medicationId, productName }`). 합계에서 0으로 넣지 않음 |
| notice | String | Y | 공통 안내 문구 |
- 기준 섭취량(`REFERENCE_MAX`)은 안전 상한이 아니므로 "기준 섭취량을 넘었어요"로만 표현한다 (기획서 영양제 탭).
- 영양제끼리 조합 안내는 하지 않는다 (추가 기능).

### Status Code

| 상태 코드 | 설명 |
| --- | --- |
| 200 OK | 확인 완료 |
| 400 Bad Request | 요청 형식 오류 |
| 503 Service Unavailable | DB 연결 실패 |

### 예외 상황

| 상황 | 응답 코드 | errorCode | 처리 |
| --- | --- | --- | --- |
| supplements가 비었거나 dailyServings가 0 이하 | 400 | INVALID_INPUT | 요청 확인 |
| DB에 없는 품목보고번호 | 200 | - | `unparsedProducts`에 넣고 나머지 계산 |
| DB 연결 실패 | 503 | AI_UNAVAILABLE | 영양제 목록만 보여주고 "잠시 후 다시 시도해 주세요." |

### 확인 필요

- 기준규격 문구의 함량이 '하루 섭취량 기준'인지 제품마다 확인. 아니면 `dailyServings` 계산 방식을 바꾼다.
- 시연 영양제 3~4종 확정 후 경고 3종(성분 초과, 약 계열 주의, 원재료 알레르기)이 모두 나오는지 확인 (시드 데이터, 정종일·유지수).
