# SAF-01

> 원본: 노션 'SAF-01' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /ai/v1/safety-check
기능명: 등록 전 안전 확인
담당자: 한수민
분류: 안전 확인
상태: 시작전
인증: 서버 간

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | SAF-01 |
| 기능 | 등록 전 안전 확인 |
| Method | POST |
| URL | `/ai/v1/safety-check` |
| 서버 | AI 서버 (FastAPI) `routers/safety_check.py` |
| 호출 주체 | 메인 서버 (약 등록, 유지수), AI 서버 내부 (상담 병용 확인·증상 문의·대화로 등록, 김규리) |
| 사용 화면 | 약 등록 - 등록 전 확인, AI 약 상담 - 같이 먹어도 돼요? / 몸이 안 좋아요 / 대화로 등록 |
| 호출 시점 | 처방약 확인·수정 후 또는 일반의약품 용법을 고른 뒤 다음으로 넘어갈 때, 상담에서 병용·증상 질문을 처리할 때 |
| 인증 | 서버 간 호출. 프론트에서 직접 부르지 않음 |
| 관련 요구사항 | REQ-016, REQ-029, REQ-030, REQ-073 |
| 설명 | 등록하려는 약(후보)을 지금 먹는 약 전체와 건강 정보에 대조해 병용금기, 같은 성분 중복, 알레르기 성분·같은 계열, 질환 주의, 연령 주의, 노인 주의(12/11 추가), 임부 금기, 수유부 주의를 확인한다. 결과는 참고 정보이고 DB에 저장하지 않으며 호출할 때마다 계산한다 (바뀐 건강 정보는 다음 확인부터 반영). |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Internal-Api-Key | `{internalApiKey}` | Y | 메인 서버 → AI 서버 호출 키. 헤더 이름 12/11 확정, 값은 환경변수 INTERNAL_API_KEY |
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
  "profile": {
    "birthDate": "1954-03-02",
    "isPregnant": false,
    "isLactating": false,
    "diseaseCodes": ["HYPERTENSION"],
    "drugAllergies": [
      { "inputName": "페니실린", "ingredientCode": "D000123", "atcCode": "J01C" }
    ]
  },
  "currentItemSeqs": ["200000001", "200000002"],
  "candidateItemSeqs": ["200000003"],
  "checks": ["CONTRAINDICATION", "DUPLICATE_INGREDIENT", "ALLERGY", "DISEASE", "AGE", "ELDERLY", "PREGNANCY", "LACTATION"]
}
```

※ 값은 예시다.

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| profile | Object | Y | 약이 들어갈 사용자의 건강 정보. 보호자가 대신 등록하면 어머니(등록 대상) 정보 |
| profile.birthDate | String (date) | N | 생년월일. 없으면 연령 주의·노인 주의를 건너뜀 |
| profile.isPregnant | Boolean | N | true일 때만 임부 금기 확인 |
| profile.isLactating | Boolean | N | true일 때만 수유부 주의 확인 |
| profile.diseaseCodes | String[] | N | 질환 코드 (`disease.code`) |
| profile.drugAllergies | Object[] | N | 약 알레르기 (`user_allergy` 중 DRUG). 식품 알레르기는 SUP-01에서 씀 |
| profile.drugAllergies[].inputName | String | Y | 고른 칩 이름. 경고 문구에 표시 |
| profile.drugAllergies[].ingredientCode | String | N | DUR 성분 코드 (D코드) |
| profile.drugAllergies[].atcCode | String | N | 같은 계열 확인용 ATC 앞자리 |
| currentItemSeqs | String[] | N | 지금 먹는 약(ACTIVE)의 품목기준코드. 처방약·일반의약품만, 영양제 제외 |
| candidateItemSeqs | String[] | Y | 등록하려는 약. 1개 이상. 약봉투 한 장의 약 여러 개를 한 번에 보낼 수 있음 |
| checks | String[] | N | 확인할 항목. 없으면 전체. 상담 병용 확인은 `CONTRAINDICATION`, `DUPLICATE_INGREDIENT`만 보냄 |
- 후보 약은 지금 먹는 약뿐 아니라 함께 보낸 다른 후보 약과도 대조한다.

### Response Body

정상 응답 예시:

```json
{
  "success": true,
  "message": "확인을 마쳤어요.",
  "data": {
    "hasWarning": true,
    "results": [
      {
        "itemSeq": "200000003",
        "itemName": "○○콜드정",
        "checked": true,
        "warnings": [
          {
            "warningType": "DUPLICATE_INGREDIENT",
            "title": "같은 성분이 있어요",
            "message": "지금 드시는 ○○정과 같은 성분(아세트아미노펜)이 들어 있어요. 약사에게 확인하세요.",
            "relatedItemSeq": "200000001",
            "relatedItemName": "○○정",
            "ingredientNames": ["아세트아미노펜"],
            "evidence": {
              "sourceType": "PERMIT_INGREDIENT",
              "sourceName": "식약처 의약품 제품 허가정보",
              "text": "아세트아미노펜 325mg"
            }
          }
        ],
        "notices": [
          {
            "noticeType": "PARTIALLY_CHECKED",
            "message": "일부 성분(△△)은 함께 먹으면 안 되는 약이 있는지 확인하지 못했어요. 약사에게 확인하세요.",
            "ingredientNames": ["△△"]
          }
        ]
      }
    ],
    "uncheckedItems": [],
    "uncheckedChecks": [],
    "notice": "참고 정보예요. 최종 판단은 약사에게 확인하세요."
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| success | Boolean | Y | 처리 성공 여부 |
| message | String | Y | 처리 결과 메시지 |
| data.hasWarning | Boolean | Y | 경고가 하나라도 있으면 true |
| data.results | Object[] | Y | 후보 약마다 하나 |
| results[].itemSeq | String | Y | 품목기준코드 |
| results[].itemName | String | N | 허가 품목명. DB에 없는 약(`DRUG_NOT_FOUND`)이면 null |
| results[].checked | Boolean | Y | `uncheckedItems`에 들어간 약이면 false. DUR 성분과 일부만 연결되거나 하나도 연결되지 않은 약은 true이고 `notices`로 알림 |
| results[].warnings | Object[] | Y | 경고 목록. 없으면 빈 배열 |
| warnings[].warningType | String | Y | 아래 경고 종류 표 |
| warnings[].title | String | Y | 카드 제목 |
| warnings[].message | String | Y | 화면에 그대로 보여줄 안내 문구 |
| warnings[].relatedItemSeq | String | N | 상대 약 (병용금기·같은 성분) |
| warnings[].relatedItemName | String | N | 상대 약 이름 |
| warnings[].ingredientNames | String[] | N | 관련 성분명 |
| warnings[].evidence | Object | Y | 근거. 화면에 출처로 표시 |
| evidence.sourceType | String | Y | `DUR_INGREDIENT` / `PERMIT_INGREDIENT` / `PERMIT_NB` / `EASY` |
| evidence.sourceName | String | Y | 출처 이름 |
| evidence.text | String | N | 금기 사유·주의사항 원문 |
| results[].notices | Object[] | Y | 등록은 되지만 알려야 할 안내 (12/28 추가). 없으면 빈 배열. 경고가 아니므로 `hasWarning`에 넣지 않음 |
| notices[].noticeType | String | Y | 아래 안내 종류 표 |
| notices[].message | String | Y | 화면에 그대로 보여줄 안내 문구 |
| notices[].ingredientNames | String[] | N | 확인하지 못한 성분명 전체. `PARTIALLY_CHECKED`일 때만 |
| data.uncheckedItems | Object[] | Y | 확인하지 못한 약. 화면에 "안전 확인을 하지 못했어요" 표시. 하나라도 있으면 등록할 수 없음 (REG-07, 12/11) |
| uncheckedItems[].itemSeq | String | Y | 품목기준코드 |
| uncheckedItems[].reason | String | Y | `DRUG_NOT_FOUND` (DB에 없음) / `NO_INGREDIENT_DATA` (성분 정보가 없거나, 연결을 확정하지 못해 보류한 성분이 있음) |
| data.uncheckedChecks | String[] | Y | 요청했고 이 사용자에게 필요하지만 확인하지 못한 항목 (`checks` 값, 12/28 추가). 없으면 빈 배열. 등록은 막지 않음. 아래 '확인하지 못한 항목' 참고 |
| data.notice | String | Y | 공통 안내 문구 |

### 경고 종류 (warningType)

경고 단계(심각도)는 나누지 않는다 (기획서 9번 추가 기능 24 '병용 경고 단계 구분'). 표시 순서는 아래 표 순서를 따른다.

| warningType | checks 값 | 내용 | 근거 데이터 | 문구 예시 |
| --- | --- | --- | --- | --- |
| CONTRAINDICATION | CONTRAINDICATION | 병용금기 | `dur_rule` (CONTRAINDICATION) → Neo4j `CONTRAINDICATED` | "함께 먹으면 안 되는 성분 조합이 있어요. 약사에게 꼭 확인하세요." |
| DUPLICATE_INGREDIENT | DUPLICATE_INGREDIENT | 같은 성분 중복 | `drug_ingredient`  • `dur_ingredient_map` | "같은 성분(○○)이 들어 있어요. 약사에게 확인하세요." |
| ALLERGY_INGREDIENT | ALLERGY | 알레르기 성분 | `user_allergy.ingredient_code` | "알레르기로 등록한 성분(○○)이 들어 있어요. 약사에게 꼭 확인하세요." |
| ALLERGY_CLASS | ALLERGY | 같은 계열 | 알레르기 칩마다 기준이 다름 (12/11): 소염진통제는 성분의 DUR 계열명('비스테로이드성 소염제', ATC 안 씀), 항생제·조영제는 제품 ATC 앞자리(페니실린 J01C는 세팔로스포린 J01D까지). repo `data/mapping/tables/allergy_chips.csv` | "주의가 필요해요, 약사에게 꼭 확인하세요." |
| DISEASE | DISEASE | 질환 주의 | `drug_caution` (DISEASE) | "○○ 질환이 있으면 확인이 필요해요." |
| AGE | AGE | 연령 주의 | `dur_rule` (AGE) + 생년월일 | "만 ○세 미만 주의 성분이 있어요. 약사에게 확인하세요." |
| ELDERLY | ELDERLY | 노인 주의 (12/11 추가) | `dur_rule` (ELDERLY) + 생년월일 (만 65세 이상) | "어르신은 주의가 필요한 성분(○○)이 있어요. 약사에게 확인하세요." |
| PREGNANCY | PREGNANCY | 임부 금기 | `dur_rule` (PREGNANCY) | "임신 중 주의가 필요한 성분이 있어요. 약사에게 꼭 확인하세요." |
| LACTATION | LACTATION | 수유부 주의 | `drug_caution` (LACTATION) | "수유 중 주의 문구가 있어요. 약사에게 확인하세요." |

### 연령·노인·임부 규칙 적용 (12/30, #149)
- 후보 약에만 적용한다. 항목마다 경고는 하나이고, 해당하는 성분이 여러 개면 `ingredientNames`와 `evidence.text`에 모은다.
- 복합제 규칙은 약에 그 성분이 모두 들어 있을 때만 적용한다. 단일 성분 규칙은 그 성분이 든 복합제에도 적용한다.
- 연령·임부 규칙은 약의 제형과 맞을 때만 적용한다. 제형은 품목명으로 읽고, 읽지 못하면 경고한다 (예: 아세트아미노펜 12세 미만은 서방정에만 적용).
- 노인 주의는 제형을 보지 않는다. 성분 규칙에는 '정제/용액주사제'만 있어도 DUR 품목정보에는 소염진통제 겔·플라스타가 들어 있다.
- 나이는 규칙의 단위(년·개월·주)로 다 채운 수를 비교한다. 문구는 가장 넓은 기준으로 쓰고, 개월·주 기준이면 "생후 ○개월 이하"처럼 쓴다.
- 날트렉손·부프로피온 복합제는 기준이 '18세 이상'인데 사유는 18세 이하에 대한 내용이다. 사유에 맞춰 '18세 이하'로 본다.
- 비고("폐동맥고혈압 치료시 제외" 등)는 판정에 쓰지 않고 `evidence.text`에 그대로 보여준다.

### 안내 종류 (noticeType)

| noticeType | 내용 | 문구 |
| --- | --- | --- |
| PARTIALLY_CHECKED | 성분 일부만 DUR 성분과 연결된 복합제 | "일부 성분(○○)은 함께 먹으면 안 되는 약이 있는지 확인하지 못했어요. 약사에게 확인하세요." 성분이 4개 이상이면 "○○, △△, □□ 외 N개" |
| PARTIALLY_CHECKED | DUR 성분과 하나도 연결되지 않은 약 | "이 약은 함께 먹으면 안 되는 약이 있는지 확인하지 못했어요. 약사에게 확인하세요." |
| PERMIT_ENDED | 허가가 끝난 약 (취하·유효기간만료 등) | "지금은 허가가 끝난 약이에요. 약사에게 확인하세요." |
| CURRENT_DRUG_PARTIALLY_CHECKED | 지금 먹는 약에 DUR 성분과 연결되지 않은 성분이 있음 | "지금 드시는 약(○○정)과 함께 먹으면 안 되는지 모두 확인하지는 못했어요. 약사에게 확인하세요." 약이 4개 이상이면 "○○정, △△정, □□정 외 N개" |
- 한 약이 여러 가지에 해당하면 표 순서대로 모두 넣는다.
- 후보 약이 DUR 성분과 하나도 연결되지 않았으면 `CURRENT_DRUG_PARTIALLY_CHECKED`는 넣지 않는다. "이 약은 ~" 안내가 이미 모든 약에 대한 것이다.
- 문구는 판단하지 않고 "참고 정보 + 약사 확인"으로 끝낸다. "먹어도 돼요", "드세요"는 쓰지 않는다 (정책정의서 4번, NFR-006).

### 확인하지 못한 항목 (uncheckedChecks)
- `ALLERGY`: 성분 코드와 ATC 코드가 모두 없는 알레르기, 항생제·조영제 알레르기인데 ATC가 없는 후보 약, 소염진통제 알레르기인데 DUR 성분과 연결되지 않은 성분이 든 후보 약이 있을 때
- `AGE`, `ELDERLY`: 생년월일이 없으면 둘 다 넣는다. 생년월일이 있어도 후보 약에 DUR 성분과 연결되지 않은 성분이 있으면 `AGE`를 넣고, 만 65세 이상이면 `ELDERLY`도 넣는다 (12/30, #149).
- `PREGNANCY`: 임신 중이고 후보 약에 DUR 성분과 연결되지 않은 성분이 있을 때 (12/30, #149)
- `DISEASE`, `LACTATION`: 아직 확인하지 않는다. 질환이 있거나 수유 중이면 넣는다.
- (12/28 결정) 질환·수유 주의는 시연 약과 많이 쓰는 약부터 문장을 뽑아 검수한다. 확인을 구현한 뒤에도 후보 약 중 검수하지 않은 약이 있으면 `DISEASE`, `LACTATION`을 넣는다. 등록은 막지 않는다.

### Status Code

| 상태 코드 | 설명 |
| --- | --- |
| 200 OK | 확인 완료 (경고 유무와 관계없이) |
| 400 Bad Request | 요청 형식 오류 |
| 401 Unauthorized | 서버 간 키 없음·불일치 |
| 503 Service Unavailable | DB·Neo4j 연결 실패 |
| 500 Internal Server Error | 서버 내부 오류 |

### 예외 상황

| 상황 | 응답 코드 | errorCode | 처리 |
| --- | --- | --- | --- |
| candidateItemSeqs가 비었거나 품목기준코드 형식(9자리 숫자)이 아님 | 400 | INVALID_INPUT | 요청 확인 |
| DB에 없는 품목기준코드 | 200 | - | 전체를 실패시키지 않고 `uncheckedItems`에 `DRUG_NOT_FOUND`로 넣음 |
| 성분 정보가 없는 약, 연결을 확정하지 못해 보류한 성분이 든 약 | 200 | - | `uncheckedItems`에 `NO_INGREDIENT_DATA`로 넣음 |
| DUR 성분과 하나도 연결되지 않은 약 | 200 | - | `notices`에 `PARTIALLY_CHECKED`로 넣음 |
| Neo4j·DB 연결 실패 | 503 | AI_UNAVAILABLE | "잠시 후 다시 시도해 주세요." |

### 확인 필요

- 건강 정보 전달 방식: 메인 서버가 DB에서 채워 요청 Body로 보낸다 (약 등록은 REG-07, 상담은 CHT-06의 context.profile). AI 서버는 서비스 테이블을 직접 읽지 않는다.
- (12/11 결정) 서버 간 인증 헤더는 `X-Internal-Api-Key`. 키가 없거나 다르면 401 `INTERNAL_KEY_INVALID`.
- (12/9 결정) 확인 실패(503)이면 등록을 막는다. 메인 서버는 확인 토큰을 발급하지 않는다 (REG-07). 대신 등록·상담 등록도 같다.
- (12/11 결정) `uncheckedItems`(`DRUG_NOT_FOUND`, `NO_INGREDIENT_DATA`)가 하나라도 있으면 등록을 막는다 (REG-07이 토큰을 발급하지 않음).
- (12/28 결정) 연결을 확정하지 못해 보류한 성분이 든 약은 `uncheckedItems`에 `NO_INGREDIENT_DATA`로 넣고 등록을 막는다. 다른 성분이 연결되어 있어도 같다.
- (12/28 결정) DUR 성분과 하나도 연결되지 않은 약은 등록을 허용하고 `notices`의 `PARTIALLY_CHECKED`로 안내한다. 같은 날 앞서 막기로 한 것을 바꿨다. 막으면 평가용 약봉투 11묶음 중 10묶음에 등록할 수 없는 약이 있었고, 바꾼 뒤에는 3묶음이다.
- (12/28 결정) 지금 먹는 약에 DUR 성분과 연결되지 않은 성분이 있으면 후보 약에 `CURRENT_DRUG_PARTIALLY_CHECKED`로 안내한다. 등록은 막지 않는다.
- (12/28 결정) 성분 일부만 DUR 성분과 연결된 복합제는 `uncheckedItems`에 넣지 않고 등록을 허용한다. 연결된 성분으로 병용금기 등을 확인하고, 확인하지 못한 성분은 `notices`의 `PARTIALLY_CHECKED`로 안내한다. 보류한 성분이 들어 있으면 등록을 막는다.
- (12/24 결정) 허가가 끝난 약은 성분을 확인하고 등록을 허용하며, `notices`의 `PERMIT_ENDED`로 안내한다. 확인하지 못한 약에 해당하면 똑같이 등록을 막는다.
- (12/11 결정) 노인 주의(DUR 노인주의 148건)를 등록 전 확인에 넣는다 (ELDERLY).
- (12/11 결정) 입력 오류는 메인 서버와 같은 `INVALID_INPUT`을 쓴다 (INVALID_REQUEST는 만들지 않음).
