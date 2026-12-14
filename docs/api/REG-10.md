# REG-10

> 원본: 노션 'REG-10' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /ai/v1/drugs/search
기능명: 의약품 이름 검색 (서버 간)
담당자: 유지수
분류: 약 등록
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | REG-10 |
| 기능 | 의약품 이름 검색 (서버 간) |
| Method | GET |
| URL | /ai/v1/drugs/search |
| 인증 | 서버 간 내부 인증 키 |
| 호출 주체 | Spring Boot (REG-05) |
| 처리 주체 | FastAPI (유지수) |
| 관련 요구사항 | 의약품 이름 검색 및 약봉투 인식 결과 수정 |
| 설명 | 전달받은 검색어를 정규화하고 의약품 DB에서 정확 일치·부분 일치·유사도 검색(pg_trgm)을 수행한다. 일반의약품 신규 등록 시 일반의약품만 검색하며, 약봉투 인식 결과 수정 시 전문·일반의약품 전체를 검색한다. REG-08·REG-09와 이름 정규화 및 DB 검색 로직을 공통으로 사용한다. |

### 입력 (Query Parameter)

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| q | String | Y | 의약품 검색어 1~50자 (REG-05와 같음) |
| type | String | N | OTC / ALL. 기본값 OTC |
| limit | Integer | N | 최대 검색 결과 수. 기본 10, 최대 20 (REG-05와 같음, 12/11) |

| type | 설명 |
| --- | --- |
| OTC | 일반의약품만 검색 |
| ALL | 전문·일반의약품 전체 검색 |

### 출력

```
{
  "query": "코푸시럽에스",
  "isCorrected": false,
  "correctedQuery": null,
  "results": [
    {
      "itemSeq": "196900058",
      "itemName": "코푸시럽에스",
      "entpName": "유한양행",
      "etcOtc": "OTC",
      "ingredientNames": ["○○"],
      "similarity": 1.0
    }
  ]
}
```

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| query | String | 최초 검색어 |
| isCorrected | Boolean | 검색어 보정 여부 |
| correctedQuery | String | 보정된 검색어. 보정하지 않았으면 null |
| results[] | Object[] | 검색 결과 목록 |
| itemSeq | String | 품목기준코드 |
| itemName | String | 공식 의약품명 |
| entpName | String | 업체명 |
| etcOtc | String | OTC / ETC |
| ingredientNames | String[] | 주성분명 (drug_ingredient). REG-05와 같음 (12/11) |
| similarity | Number | 유사도 0~1. 정확 일치는 1.0. REG-05와 같음 (12/11) |

### 검색 결과 처리

| 결과 | 처리 방식 |
| --- | --- |
| 정확·부분 일치 | 검색 결과 반환 |
| 오타 보정 | 유사도 검색 결과 및 보정 정보 반환 |
| 유사 제품 여러 개 | 후보 목록 반환. 사용자가 직접 선택 |
| 검색 결과 없음 | results: [] 반환 |
| 잘못된 검색 조건 | INVALID_INPUT |
| 검색 서비스 이용 불가 | AI_UNAVAILABLE |

### 상태 코드

| HTTP | errorCode | 설명 |
| --- | --- | --- |
| 200 | - | 검색 성공 (검색 결과 없음 포함) |
| 400 | INVALID_INPUT | 검색어 누락 또는 검색 조건 오류 |
| 401 | INTERNAL_KEY_INVALID | 서버 간 인증 실패 |
| 503 | AI_UNAVAILABLE | 검색 서비스 이용 불가 |

### 처리 시 유의사항

- 외부 공공데이터 API를 매번 호출하지 않고 적재된 의약품 DB를 사용한다.
- 검색 범위(OTC / ALL)를 유사도 검색 및 오타 보정에도 동일하게 적용한다.
- 검색 결과가 없거나 유사 제품이 여러 개일 경우 특정 제품을 임의로 확정하지 않는다.
- 의약품 상세정보 및 허가 용법은 DRG-01, DRG-02에서 조회한다.
- 단순 의약품 검색에는 LLM을 필수로 사용하지 않는다.

### 확인 필요

- REG-05와 검색 조건, limit 기본값 및 응답 필드 통일.
- 의약품명 정규화 방식 및 pg_trgm 검색 기준은 데이터 담당자(한수민)와 통일.
- 서버 간 인증 헤더명은 공통 인증 규칙에 따름.
