# DRG-01

> 원본: 노션 'DRG-01' 페이지 · 2026-12-29 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /ai/v1/drugs/{itemSeq}
기능명: 의약품 정보 조회
담당자: 한수민
분류: 의약품 정보
상태: 작성완료
인증: 서버 간

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | DRG-01 |
| 기능 | 의약품 정보 조회 |
| Method | GET |
| URL | `/ai/v1/drugs/{itemSeq}` |
| 서버 | AI 서버 (FastAPI) `routers/drugs.py` |
| 호출 주체 | 메인 서버 (약 상세, 유지수), AI 서버 내부 (약 정보 질문·추가 복용 계산, 김규리) |
| 사용 화면 | 내 약 서랍 - 약 상세 (효능·주의사항, 출처), AI 약 상담 |
| 호출 시점 | 약 상세에 들어갈 때, 상담에서 특정 약 정보가 필요할 때 |
| 인증 | 서버 간 호출 |
| 관련 요구사항 | REQ-045, REQ-039, REQ-031, REQ-072 |
| 설명 | 품목기준코드 하나의 허가 정보, 성분·함량, 효능·용법·주의사항 문서를 돌려준다. 일반의약품은 e약은요, 처방약과 e약은요에 없는 일반의약품은 허가정보 상세 문서를 쓰고 출처를 함께 준다. 성분 함량은 출처별 세 값으로 나눠 준다 (12/22 결정, 아래 '성분 함량'). |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Internal-Api-Key | `{internalApiKey}` | Y | 서버 간 호출 키 |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| itemSeq | String | Y | 품목기준코드 (9자리) |

### Query Parameter

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| fields | String | N | 쉼표로 구분. `ingredients`, `info`. 없으면 전체. 요청하지 않은 부분은 null |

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
    "entpName": "○○제약",
    "etcOtc": "OTC",
    "atcCode": "N02BE01",
    "ingredients": [
      {
        "mtralCode": "M000001",
        "durCodes": ["D000147"],
        "ingredientName": "아세트아미노펜",
        "activeAmount": 500,
        "saltAmount": 500,
        "itemNameAmount": 500,
        "unit": "mg",
        "perAmount": 1,
        "perUnit": "정"
      }
    ],
    "info": {
      "efficacy": "이 약은 두통, 치통, 발열 등에 사용합니다.",
      "usage": "성인 1회 1~2정씩 1일 3~4회 4~6시간 간격으로 복용합니다.",
      "caution": "매일 세 잔 이상 정기적으로 술을 마시는 사람은 ...",
      "interaction": "...",
      "sideEffect": "..."
    },
    "source": {
      "sourceType": "EASY",
      "sourceName": "식약처 의약품개요정보(e약은요)",
      "updatedDate": "2025-06-30"
    }
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| itemSeq | String | Y | 품목기준코드 |
| itemName | String | Y | 허가 품목명 |
| entpName | String | N | 업체명 |
| etcOtc | String | Y | `ETC` / `OTC` |
| atcCode | String | N | ATC 코드 |
| ingredients[] | Object[] | N | 주성분과 함량 (`drug_ingredient`). 추가 복용 계산에 씀. `fields`로 요청하지 않으면 null |
| ingredients[].mtralCode | String | Y | 주성분 코드(M코드) |
| ingredients[].durCodes | String[] | Y | 이어진 DUR 성분 코드(D코드) 전부. 여러 개일 수 있고, 연결이 없으면 빈 배열 (12/29 추가) |
| ingredients[].activeAmount | Number | N | 유효성분 기준 함량. 성분정보의 "○○으로서 N mg"에서 채움. 그 문구가 없고 염이 아닌 성분(성분명이 DUR 성분명과 같음. 끝의 `(미분화)`는 떼고 비교)이면 `saltAmount`와 같은 값. 그 밖은 null |
| ingredients[].saltAmount | Number | N | 염 기준 원료 함량. `drug_ingredient.amount`, 없으면 성분정보의 "분량". 둘 다 없거나 두 값이 1% 넘게 다르면 null (아래 '성분 함량') |
| ingredients[].itemNameAmount | Number | N | 품목명에 적힌 함량. 단일 성분 약만 채우고, 복합제는 null. 기준(유효성분·염)을 알 수 없어 합산에 쓰지 않음 |
| ingredients[].unit | String | N | 세 값의 공통 단위. 환산할 수 있으면 `mg`로 통일 (마이크로그램·그램 → mg). 환산할 수 없는 단위(아이유 등)면 원래 단위이고, 그 단위로 맞출 수 없는 값은 null |
| ingredients[].perAmount | Number | N | 함량의 기준 분량. 허가정보 성분정보의 '총량'에서 읽음 (예: 1정 → 1, 100mL 중 → 100). 읽을 수 없거나 총량이 여러 개인 약이면 null |
| ingredients[].perUnit | String | N | 기준 단위. `정` / `캡슐` / `포` / `mL` / `g` / `회`. 복용량 단위(`medication.dose_unit`)와 같은 말. `회`는 '1회 4그램'처럼 1회분 기준 |
| info | Object | N | 효능·용법·주의사항. `fields`로 요청하지 않으면 null |
| info.efficacy | String | N | 효능 |
| info.usage | String | N | 용법 |
| info.caution | String | N | 주의사항 (경고 포함) |
| info.interaction | String | N | 상호작용 (e약은요만) |
| info.sideEffect | String | N | 부작용 (e약은요만) |
| source | Object | N | `info`의 출처. `info`가 null이면 null |
| source.sourceType | String | Y | `EASY` (e약은요에 있는 일반의약품) / `PERMIT` (처방약과 e약은요에 없는 일반의약품, 허가정보 상세 문서) |
| source.sourceName | String | Y | 출처 이름. 약 상세에 그대로 표시 |
| source.updatedDate | String (date) | N | 원본 수정일 |

### 성분 함량 (12/22 결정)

- `drug_ingredient.amount`는 염 기준 원료 함량이라 품목명·약봉투 함량과 다를 수 있다 (리피토정20밀리그램: 품목명 20mg, amount 21.7 / 노바스크정5밀리그람: 5mg, 6.944). 그래서 출처별로 나눠 주고, 하나로 합치지 않는다.
- 품목명 함량도 유효성분 기준이라고 볼 수 없다. 로자딘정50mg(로사르탄칼륨)처럼 품목명이 염 기준인 약이 있다 ("로사르탄으로서 45.8mg").
- 염이 아닌 성분에는 "○○으로서" 문구가 없다 (아세트아미노펜 1,171건 중 0건, 12/22 유지수 실측). 그래서 성분명이 DUR 성분명과 같으면 염이 아닌 것으로 보고 `activeAmount`에 `saltAmount`를 넣는다. 아세트아미노펜·이부프로펜·나프록센은 모든 행이 DUR 성분명과 같고, 로사르탄칼륨·아토르바스타틴칼슘삼수화물은 0행이다 (12/22 로컬 DB).
- 성분명 끝의 `(미분화)`는 입자를 잘게 갈았다는 표시라 떼고 비교한다 (12/29 추가). 예: 어린이타이레놀현탁액의 '아세트아미노펜(미분화)'는 `activeAmount`도 100mL당 3,200mg이다. 과립·제피세립은 다른 원료 무게가 섞여 떼지 않는다 (어린이타이레놀산160밀리그램: 과립 177.778mg, 아세트아미노펜으로서 160mg).
- `perAmount`·`perUnit`은 허가정보 `material_name`의 '총량'을 적재할 때 읽어 `drug_ingredient`에 저장한다 (12/22 결정). 정상 약 35,179개 중 30,664개(약 87%)의 총량을 읽었다: 개수(1정·1캡슐·1포) 24,292 · 부피·무게(100mL 중) 5,858 · 1회분 514 (12/29 구현 결과). 바이알·매처럼 `perUnit`에 없는 단위는 읽지 않는다. 한 약에 총량이 여러 개(내수용·수출용, 패치 크기별 등)이거나 같은 성분이 여러 행이면 함량이 어느 총량 기준인지 알 수 없어 null이다. 정상 약의 성분 70,115행 중 53,803행에 값이 있다.
- `drug_ingredient.amount`와 성분정보의 "분량"이 1% 넘게 다르면 `saltAmount`는 null이다 (12/29 결정). 식약처 원본부터 두 값이 다른 약이 있고 어느 쪽이 맞는지 알 수 없다. 예: 속콜플러스연질캡슐 아세트아미노펜 amount 4.2mg, 분량 300mg. 정상 약의 성분 990행이 해당한다.
- 한 약에 같은 성분이 여러 번 적혀 있으면(이층정 등) 분량을 모두 더한 값이 `amount`와 같을 때만 `saltAmount`로 쓰고, 아니면 null이다 (12/29 결정). 예: 325mg씩 두 번 적힌 약 중 타이레놀8시간이알서방정은 amount가 650이라 650, 엔시드8시간이알서방정650mg은 325라 null. 2,556행이 null이다.
- 위 두 경우 염이 아닌 성분은 `activeAmount`도 null이다.
- 복용한 성분 양 = 함량 × (복용량 ÷ `perAmount`). 복용량 단위가 `perUnit`과 다르거나 `perAmount`가 null이면 계산하지 않는다.
- 합산·비교 방법은 DRG-02 '성분 하루 최대 용량'을 따른다.

### 문서 출처 (12/29 결정)

- 일반의약품은 e약은요를 쓴다. e약은요에 없으면 허가정보 상세 문서로 대신하고 `sourceType`을 `PERMIT`으로 준다. 정상 일반의약품 8,578개 중 3,851개가 해당한다.

### Status Code

| 상태 코드 | 설명 |
| --- | --- |
| 200 OK | 조회 완료 |
| 400 Bad Request | 품목기준코드 형식 오류 |
| 404 Not Found | DB에 없는 약 |
| 503 Service Unavailable | DB 연결 실패 |

### 예외 상황

| 상황 | 응답 코드 | errorCode | 처리 |
| --- | --- | --- | --- |
| itemSeq가 9자리 숫자가 아님 | 400 | INVALID_INPUT | 요청 확인 |
| DB에 없는 약 | 404 | DRUG_NOT_FOUND | 약 상세에 "확인된 정보가 없어요" |
| 문서 항목이 비어 있음 | 200 | - | 해당 필드 null. 화면은 "확인된 정보가 없어요" |

### 확인 필요

- (12/29 유지수 확인) 약 상세(DRW-02)는 메인 서버가 테이블을 JPA로 직접 읽지 않고 이 API를 `fields=info`로 부른다.
- `DRUG_NOT_FOUND` errorCode를 공통 ErrorCode에 추가 (정종일).
- (12/29 김규리 확인) 여러 약의 같은 성분은 `durCodes`가 하나라도 겹치거나 `mtralCode`가 같으면 묶는다. D코드가 연결되지 않은 성분은 M코드가 같을 때만 묶인다.
- (12/29 정종일 확인) `drug_ingredient`에 `per_amount`·`per_unit` 칸을 추가한다. 기존 DB는 칸을 추가하고 `load_drug.py`를 다시 실행해야 한다.
