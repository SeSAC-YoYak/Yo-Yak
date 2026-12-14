# DRG-01

> 원본: 노션 'DRG-01' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /ai/v1/drugs/{itemSeq}
기능명: 의약품 정보 조회
담당자: 한수민
분류: 의약품 정보
상태: 시작전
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
| 설명 | 품목기준코드 하나의 허가 정보, 성분·함량, 효능·용법·주의사항 문서를 돌려준다. 일반의약품은 e약은요, 처방약은 허가정보 상세 문서를 쓰고 출처를 함께 준다. |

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
| fields | String | N | 쉼표로 구분. `ingredients`, `info`. 없으면 전체 |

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
      { "mtralCode": "M000001", "ingredientName": "아세트아미노펜", "amount": 500, "unit": "mg" }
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
| ingredients[] | Object[] | Y | 주성분과 함량 (`drug_ingredient`). 추가 복용 계산에 씀 |
| info.efficacy | String | N | 효능 |
| info.usage | String | N | 용법 |
| info.caution | String | N | 주의사항 (경고 포함) |
| info.interaction | String | N | 상호작용 (e약은요만) |
| info.sideEffect | String | N | 부작용 (e약은요만) |
| source.sourceType | String | Y | `EASY` (일반의약품) / `PERMIT` (처방약, 허가정보 상세 문서) |
| source.sourceName | String | Y | 출처 이름. 약 상세에 그대로 표시 |
| source.updatedDate | String (date) | N | 원본 수정일 |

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

- 약 상세에서 메인 서버가 `drug`·`drug_easy_info` 테이블을 JPA로 직접 읽을지, 이 API를 부를지 (유지수). 직접 읽으면 이 API는 상담용으로만 쓴다.
- `DRUG_NOT_FOUND` errorCode를 공통 ErrorCode에 추가 (정종일).
