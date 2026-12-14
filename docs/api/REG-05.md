# REG-05

> 원본: 노션 'REG-05' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/drugs/search
기능명: 의약품 이름 검색
담당자: 유지수
분류: 약 등록
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | REG-05 |
| 기능 | 의약품 이름 검색 |
| Method | GET |
| URL | `/api/v1/drugs/search` (메인) → `/ai/v1/drugs/search` (AI 서버) |
| 서버 | 메인 서버 → AI 서버 (이름 정규화 모듈) |
| 사용 화면 | SCR-013 이름으로 검색, SCR-012 [다른 약이에요]·[+ 빠진 약 추가] |
| 호출 시점 | 검색어를 입력하고 검색할 때 |
| 인증 | 필요 |
| 관련 요구사항 | REQ-011, REQ-014 |
| 설명 | 약 이름을 정규화(mg↔밀리그램, 괄호·띄어쓰기)한 뒤 `drug.item_name_norm`에서 비슷한 글자 검색(pg_trgm)으로 찾는다. 입력한 이름이 없으면 가장 비슷한 이름으로 찾았다고 알려준다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Query Parameter

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| q | String | Y | 검색어 1~50자 |
| type | String | N | `OTC`(기본, 이름 검색 등록) / `ALL`(약봉투 확인에서 처방약 교체) |
| limit | Integer | N | 기본 10, 최대 20 |

### Response Body

```json
{
  "success": true,
  "message": "검색했어요.",
  "data": {
    "query": "타이래놀",
    "isCorrected": true,
    "correctedQuery": "타이레놀",
    "results": [
      {
        "itemSeq": "200000004",
        "itemName": "타이레놀정500밀리그램(아세트아미노펜)",
        "entpName": "○○제약",
        "etcOtc": "OTC",
        "ingredientNames": ["아세트아미노펜"],
        "similarity": 0.82
      }
    ]
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| isCorrected | Boolean | Y | true면 "'타이래놀'은 없어서 비슷한 이름 '타이레놀'로 찾았어요" |
| correctedQuery | String | N | 보정한 검색어 |
| results[] | Object[] | Y | 비어 있으면 '확인 필요' 카드 (고치기 전 등록 불가) |
| results[].similarity | Number | Y | 유사도 0~1 |

### AI 서버 연동 (`GET /ai/v1/drugs/search`)

- 같은 Query·응답 구조, 헤더 `X-Internal-Api-Key`. 메인 서버는 그대로 전달한다.

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 검색 성공 (결과 0건 포함) | - | - |
| 400 Bad Request | q 비었거나 50자 초과 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 503 Service Unavailable | AI 서버 실패 | AI_UNAVAILABLE | 잠시 후 다시 시도해 주세요. |
