# DRG-02

> 원본: 노션 'DRG-02' 페이지 · 2026-12-30 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /ai/v1/drugs/{itemSeq}/dosage-limits
기능명: 허가 용법·하루 최대 용량 조회
담당자: 한수민
분류: 의약품 정보
상태: 작성완료
인증: 서버 간

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | DRG-02 |
| 기능 | 허가 용법·하루 최대 용량 조회 |
| Method | GET |
| URL | `/ai/v1/drugs/{itemSeq}/dosage-limits` |
| 서버 | AI 서버 (FastAPI) `routers/drugs.py` |
| 호출 주체 | 메인 서버 (일반의약품 용법 선택, 유지수), AI 서버 내부 (추가 복용 문의·대화로 약 수정, 김규리) |
| 사용 화면 | 약 등록 - 일반의약품 용법, AI 약 상담 - 더 먹어도 돼요? |
| 호출 시점 | 일반의약품 용법 화면에 들어갈 때, 상담에서 추가 복용을 물을 때 |
| 인증 | 서버 간 호출 |
| 관련 요구사항 | REQ-015, REQ-031, REQ-035, REQ-072 |
| 설명 | 나이에 맞는 1회 용량·하루 횟수 선택 범위와 하루 최대 용량을 돌려준다. 하루 최대 용량은 DUR 용량주의 → 허가정보 용법 문서 → 1회·하루 횟수 최대값 곱 순서로 채운 값이다 (정책정의서 5번). |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Internal-Api-Key | `{internalApiKey}` | Y | 서버 간 호출 키 |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| itemSeq | String | Y | 품목기준코드 |

### Query Parameter

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| age | Integer | N | 만 나이. 있으면 해당 나이 범위만 `applied`에 담음. 생년월일 대신 나이만 받는다 |

### Request Body

없음

### Response Body

```json
{
  "success": true,
  "message": "조회했어요.",
  "data": {
    "itemSeq": "200000004",
    "itemName": "○○정500밀리그램(아세트아미노펜)",
    "applied": {
      "ageFrom": 15,
      "ageTo": null,
      "doseMin": 1,
      "doseMax": 2,
      "doseUnit": "정",
      "freqMin": 1,
      "freqMax": 4,
      "dailyMax": 8,
      "dailyMaxUnit": "정",
      "limitSource": "UD_DOC",
      "sourceText": "성인 1회 1~2정씩 1일 3~4회 ..."
    },
    "limits": [],
    "ingredientDailyMax": [
      {
        "ingredientName": "아세트아미노펜",
        "maxDailyQty": "아세트아미노펜 4,000밀리그램",
        "maxAmount": 4000,
        "maxUnit": "mg",
        "basis": "ACTIVE",
        "period": "DAY",
        "condition": null,
        "formName": "정제",
        "sourceName": "식약처 DUR 성분정보(용량주의)"
      }
    ]
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| applied | Object | N | `age`에 맞는 범위. `age`가 없거나 맞는 범위가 없으면 null. 나이가 적히지 않은 성인 범위는 만 19세부터 맞는 것으로 봄 (12/29 결정) |
| applied.doseMin / doseMax | Number | Y | 1회 최소·최대량 (선택 범위) |
| applied.doseUnit | String | Y | 단위 (정 / 캡슐 / 포 / mL) |
| applied.freqMin / freqMax | Integer | Y | 하루 최소·최대 횟수 |
| applied.dailyMax | Number | N | 하루 최대 용량 |
| applied.dailyMaxUnit | String | N | 하루 최대 용량 단위 |
| applied.limitSource | String | Y | `DUR_CAPACITY` / `UD_DOC` / `CALCULATED` / `EASY_DOC`(e약은요에 적힌 값) / `EASY_CALCULATED`(e약은요에 하루 최대가 없어 1회 최대량 × 하루 최대 횟수로 계산한 값, 12/30 추가) |
| applied.sourceText | String | N | 근거 원문 |
| limits[] | Object[] | Y | `age`가 없을 때 나이별 범위 전체 (`applied`와 같은 구조) |
| ingredientDailyMax[] | Object[] | Y | 성분 기준 하루 최대 용량 (DUR 용량주의). 같은 성분 합산 비교에 씀. 복합제 규칙은 성분별로 항목을 나눠 줌 |
| ingredientDailyMax[].maxDailyQty | String | N | DUR 원문 (MAX_QTY). 규칙끼리 값이 달라 `maxAmount`를 정하지 못하면 null (12/30 결정) |
| ingredientDailyMax[].maxAmount | Number | N | 최대량 숫자. 숫자 하나로 만들 수 없으면 null (판정에 쓰지 않음) |
| ingredientDailyMax[].maxUnit | String | N | 단위. 마이크로그램·그램은 `mg`로 환산. 아이유·메가베크렐 등은 원래 단위 |
| ingredientDailyMax[].basis | String | Y | `SALT`(염 이름으로 적힘) / `ACTIVE`(유효성분 이름으로 적힘) / `UNKNOWN`(숫자만 있음) |
| ingredientDailyMax[].period | String | Y | `DAY` / `WEEK`(주1회 등). WEEK는 하루 합계 비교에 쓰지 않음 |
| ingredientDailyMax[].condition | String | N | 적용 조건 원문 ("고령자", "남성", "조현병" 등). 있으면 판정에 쓰지 않고 '확인 필요' |
| ingredientDailyMax[].formName | String | N | 규칙의 제형 원문. 서버가 이 약의 제형에 맞는 규칙만 내림 |
- 앱은 용량을 정해주지 않고 허가 정보만 보여준다. 범위를 넘는 선택을 막는 것(`DOSAGE_LIMIT_EXCEEDED`)은 메인 서버가 이 값으로 검사한다.

### 성분 하루 최대 용량 (12/22 결정)

**MAX_QTY 나누기** (DUR 용량주의 632건, 12/22 로컬 DB)

| 형태 | 건수 | 처리 |
| --- | --- | --- |
| 성분명 + 숫자 + 단위 하나 (`독세핀 6밀리그램`) | 543 | maxAmount·maxUnit으로 나눔 |
| 복합제 `/` (`캅토프릴 100 밀리그램/히드로클로로티아지드 50밀리그램`) | 55 | 성분별 항목으로 나눔. 성분을 알 수 없는 `N/N/N`은 null |
| 주 단위 (`둘라글루타이드 주1회 1.5밀리그램`) | 7 | `period: WEEK` |
| 조건 괄호 (`(고령자)멕사졸람 1.5밀리그램`) | 4 | `condition`에 원문. `(18F)`·`(미분화)`는 성분 이름의 일부라 조건 아님 |
| 값 없음·"비고 참고"·그 밖 | 23 | maxAmount null |

**제형별 규칙**: 같은 성분인데 제형에 따라 값이 다른 단일제가 24개 있다 (플레카이니드 정제 400 / 주사 600). 서버가 이 약의 제형에 맞는 규칙만 내린다. `drug`에 제형 칸이 없어 품목명(정·캡슐·주 등)으로 맞추고, 맞출 수 없으면 그 성분의 maxAmount는 null이다. 규칙의 제형이 '고형제/반고형제/액제'면 모든 제형에 적용한다. 정상 약 35,179개 중 993개는 품목명에서 제형을 읽지 못했고, 혈액제제·의료용 가스·한약이 많다 (12/29 로컬 DB).

**추가 복용 판정** (DRG-01 성분 함량과 함께 쓸 때, 12/21·12/22 결정)

- 오늘 먹은 약, 오늘 남은 복용 일정의 양, 더 먹으려는 약의 같은 성분을 더해 비교한다. 판정은 확실히 말할 수 있는 만큼만 하고 추정하지 않는다.
- 같은 성분은 DRG-01 `durCodes`가 하나라도 겹치거나 `mtralCode`가 같은 성분이다. `mtralCode`가 다른 성분이 섞이면 `saltAmount` 합계는 쓰지 않고 `activeAmount` 합계로만 판정한다. 그것으로 확실하지 않으면 '확인 필요' (12/29 결정).
- 비교하는 두 성분 중 하나라도 `durCodes`가 비어 있고 한쪽 성분명이 다른 쪽에 들어 있으면, '초과 아님' 대신 '확인 필요'로 둔다. DUR 연결이 빠진 같은 성분일 수 있다 (예: 아세트아미노펜 / 아세트아미노펜과립). 이름이 겹치지 않는 성분에는 적용하지 않는다 (12/29 김규리 결정).
- 위 기준의 예외: '니코틴'과 '니코틴산'으로 시작하는 성분(니코틴산아미드, 니코틴산벤질 등)은 이름이 겹쳐도 다른 성분으로 본다. 니코틴산과 니코틴산아미드 사이는 위 기준대로 '확인 필요'로 둔다 (12/29 김규리 결정).
- 약마다 성분 양 = 함량 × (복용량 ÷ DRG-01 `perAmount`). 복용량 단위가 `perUnit`과 다르거나 `perAmount`가 null이면 그 약의 양은 null이다.
- `basis`가 `SALT`면 `saltAmount` 합계, `ACTIVE`면 `activeAmount` 합계를 최대량과 비교한다. 그 합계를 쓸 수 없으면 아래 `UNKNOWN` 규칙으로 판정한다.
- `UNKNOWN`이면: 염 합계 ≤ 최대량이면 '초과 아님', 유효성분 합계 > 최대량이면 '초과', 그 밖은 '확인 필요'. 이 규칙은 염 함량 ≥ 유효성분 함량을 전제로 한다.
- 더하는 약 중 하나라도 `saltAmount` < `activeAmount`인 약이 있으면 위 전제가 깨지므로 그 성분은 '확인 필요'. 단일 성분·mg 약 4,143개 중 37개 (주사제 단위 차이가 많고, 먹는 약도 있음: 나이시드캡슐150㎎ 150 / 240, 12/22 유지수 실측).
- 더하는 약 중 하나라도 필요한 값이 null이면 그 기준의 합계는 쓰지 않는다. 단위가 서로 다르고 환산할 수 없어도 같다.
- 같은 성분인데 약마다 최대량이 다르면: 가장 작은 값 이하면 '초과 아님', 가장 큰 값을 넘으면 '초과', 그 사이는 '확인 필요'.
- `period`가 `WEEK`이거나 `condition`이 있으면 '확인 필요'.
- `maxAmount`가 null이거나 `ingredientDailyMax`가 빈 배열이면: 그 성분이 한 제품에서만 오는 경우 `applied.dailyMax`(제품 단위, 예: 하루 8정)와 그 제품의 오늘 총 복용량을 비교한다 (정책정의서 5번 순서). 여러 제품에서 오거나 `applied.dailyMax`도 null이면 '확인 필요'.

### Status Code

| 상태 코드 | 설명 |
| --- | --- |
| 200 OK | 조회 완료 |
| 400 Bad Request | 형식 오류 |
| 404 Not Found | DB에 없는 약 |
| 503 Service Unavailable | DB 연결 실패 |

### 예외 상황

| 상황 | 응답 코드 | errorCode | 처리 |
| --- | --- | --- | --- |
| itemSeq 형식 오류, age가 음수 | 400 | INVALID_INPUT | 요청 확인 |
| DB에 없는 약 | 404 | DRUG_NOT_FOUND | 메인 서버는 '확인 필요'로 처리 |
| 용법 범위를 만들지 못한 약 (문서 파싱 실패) | 200 | - | `applied: null`, `limits` 빈 배열. 화면은 "허가 용법을 확인하지 못해 등록할 수 없어요". 메인 서버는 등록을 막음(DOSAGE_LIMIT_UNAVAILABLE, 12/9 결정) |

### 확인 필요

- (12/9 결정) 용법 범위를 만들지 못한 일반의약품은 등록하지 않는다. 보호자 대신 등록·상담 등록도 같다.
- 처방약도 이 API로 하루 최대 용량을 볼지. 지금은 추가 복용 계산에서 처방약 용량은 판단하지 않는다.
- 조건이 붙은 규칙 중 "(고령자)"는 나이로 적용 여부를 정할 수 있다. 지금은 4건뿐이라 모두 '확인 필요'로 둔다.
