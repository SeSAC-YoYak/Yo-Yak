# DIS-01

> 원본: 노션 'DIS-01' 페이지 · 2026-12-30 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /ai/v1/diseases/{diseaseCode}/cautions
기능명: 질환 주의 약 조회
담당자: 한수민
분류: 질환
상태: 작성완료
인증: 서버 간

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | DIS-01 |
| 기능 | 질환 주의 약 조회 |
| Method | GET |
| URL | `/ai/v1/diseases/{diseaseCode}/cautions` |
| 서버 | AI 서버 (FastAPI) `routers/diseases.py` |
| 호출 주체 | AI 서버 내부 (질병 정보 검색, 김규리) |
| 사용 화면 | AI 약 상담 - "이 병에 조심할 약은?" |
| 호출 시점 | 상담에서 질병 정보 질문으로 분류됐을 때 |
| 인증 | 서버 간 호출 |
| 관련 요구사항 | REQ-040 (Should), REQ-073 |
| 설명 | 질환 코드로 주의가 필요한 약·성분과 근거 문장을 돌려준다. 진단은 하지 않고 일반 정보와 주의할 약 성분만 출처와 함께 안내하는 데 쓴다. 6주차 Should 점검(1/4) 후 진행한다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Internal-Api-Key | `{internalApiKey}` | Y | 서버 간 호출 키 (내부 함수 호출이면 생략) |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| diseaseCode | String | Y | 질환 코드 (`disease.code`, 예: HYPERTENSION) |

### Query Parameter

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| etcOtc | String | N | `OTC` / `ETC`. 기본 `OTC` (전문의약품은 안내하지 않음) |
| limit | Integer | N | 최대 개수. 기본 10, 최대 30 |

### Request Body

없음

### Response Body

```json
{
  "success": true,
  "message": "조회했어요.",
  "data": {
    "diseaseCode": "HYPERTENSION",
    "diseaseName": "고혈압",
    "hasEvidence": true,
    "items": [
      {
        "itemSeq": "200000005",
        "itemName": "○○코정",
        "ingredientNames": ["슈도에페드린염산염"],
        "sentence": "고혈압 환자는 복용 전 의사 또는 약사와 상의할 것",
        "sourceField": "atpn",
        "sourceName": "식약처 의약품개요정보(e약은요)",
        "extractMethod": "SEARCH"
      }
    ]
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| diseaseCode | String | Y | 질환 코드 |
| diseaseName | String | Y | 질환명 |
| hasEvidence | Boolean | Y | 결과가 없으면 false → "확인된 정보가 없어요" |
| items[].itemSeq | String | Y | 품목기준코드 |
| items[].itemName | String | Y | 허가 품목명 |
| items[].ingredientNames | String[] | Y | 주성분명 |
| items[].sentence | String | Y | 근거 문장 (`drug_caution` DISEASE) |
| items[].sourceField | String | Y | `atpn` / `NB_DOC` |
| items[].sourceName | String | Y | 출처 이름 |
| items[].extractMethod | String | Y | `SEARCH` / `LLM` (질환 주의 비교 실험 구분) |

### Status Code

| 상태 코드 | 설명 |
| --- | --- |
| 200 OK | 조회 완료 (0개 포함) |
| 400 Bad Request | 형식 오류 |
| 404 Not Found | 없는 질환 코드 |
| 503 Service Unavailable | DB 연결 실패 |

### 예외 상황

| 상황 | 응답 코드 | errorCode | 처리 |
| --- | --- | --- | --- |
| limit 범위 밖 | 400 | INVALID_REQUEST | 요청 확인 |
| 없는 질환 코드 | 404 | DISEASE_NOT_FOUND | 상담에서 일반 검색(SRC-01)으로 넘김 |
| 결과 없음 | 200 | - | `hasEvidence: false` |

### 확인 필요

- 질환 주의 비교 실험 결과에 따라 기본 `extractMethod`를 정한다 (사람 검수한 `is_reviewed` 행만 보여줄지 포함).
- `DISEASE_NOT_FOUND` errorCode 추가 여부 (정종일).
