# SRC-01

> 원본: 노션 'SRC-01' 페이지 · 2026-12-18 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /ai/v1/search
기능명: 의약품 정보 검색 (하이브리드)
담당자: 한수민
분류: 검색
상태: 시작전
인증: 서버 간

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | SRC-01 |
| 기능 | 의약품 정보 검색 (하이브리드 검색 + 리랭커) |
| Method | POST |
| URL | `/ai/v1/search` |
| 서버 | AI 서버 (FastAPI) `retrieval/`, `routers/search.py` |
| 호출 주체 | AI 서버 내부 (상담 에이전트형 RAG, 김규리), 평가 코드 (김성은) |
| 사용 화면 | AI 약 상담 (증상 문의, 병용 확인의 상호작용 문장, 부작용 대조, 약 정보 질문) |
| 호출 시점 | 상담 그래프의 검색 노드에서 |
| 인증 | 서버 간 호출 |
| 관련 요구사항 | REQ-074, REQ-030, REQ-029, REQ-034, REQ-039 |
| 설명 | e약은요와 허가정보 문서 조각(`doc_chunk`)에서 약 이름은 키워드(BM25)로, 증상·효능 표현은 의미(벡터)로 찾고 리랭커로 순위를 다시 매긴다. 근거로 쓸 만한 결과가 없으면 `hasEvidence: false`를 돌려줘 상담에서 "확인된 정보가 없어요"로 답하게 한다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Internal-Api-Key | `{internalApiKey}` | Y | 서버 간 호출 키 (내부 함수 호출이면 생략) |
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
  "query": "머리가 아프고 열이 나요",
  "searchType": "SYMPTOM",
  "filters": {
    "etcOtc": "OTC",
    "itemSeqs": [],
    "sections": ["효능"],
    "sourceTypes": ["EASY"]
  },
  "topK": 5,
  "useRerank": true
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| query | String | Y | 검색어 (마스킹된 사용자 문장). 1~500자 |
| searchType | String | N | `AUTO`(기본) / `NAME` / `SYMPTOM`. AUTO는 약 이름이 보이면 키워드 가중치를 높임 |
| filters.etcOtc | String | N | `OTC` / `ETC`. 증상 문의는 `OTC`만 (전문의약품 안내 안 함) |
| filters.itemSeqs | String[] | N | 이 약들 안에서만 검색 (예: 먹는 약의 상호작용 문장) |
| filters.sections | String[] | N | `효능` / `용법` / `주의` / `상호작용` / `부작용` |
| filters.sourceTypes | String[] | N | `EASY` / `PERMIT_EE` / `PERMIT_UD` / `PERMIT_NB` |
| topK | Integer | N | 돌려줄 개수. 기본 5, 최대 20 |
| useRerank | Boolean | N | 리랭커 사용. 기본 true. 단계별 비교 실험에서 false로 씀 |
- `SYMPTOM`은 증상-효능 매핑표(`/data`, AI ① 작성)로 "머리 아파요" → "두통, 해열·진통"처럼 허가 효능 표현을 덧붙여 검색한다.
- 검색어 임베딩은 OpenAI 호출이므로 `clients/` 공통 모듈(마스킹 포함)로만 한다.

### Response Body

```json
{
  "success": true,
  "message": "검색을 마쳤어요.",
  "data": {
    "searchTypeUsed": "SYMPTOM",
    "expandedTerms": ["두통", "해열", "진통"],
    "hasEvidence": true,
    "results": [
      {
        "chunkId": 10231,
        "itemSeq": "200000004",
        "itemName": "○○정",
        "etcOtc": "OTC",
        "sourceType": "EASY",
        "sourceName": "식약처 의약품개요정보(e약은요)",
        "section": "효능",
        "content": "이 약은 두통, 치통, 발열 등에 사용합니다.",
        "score": 0.87,
        "keywordScore": 0.41,
        "vectorScore": 0.79,
        "rerankScore": 0.87
      }
    ]
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| searchTypeUsed | String | Y | 실제로 쓴 검색 방식 |
| expandedTerms | String[] | N | 매핑표로 덧붙인 효능 표현 |
| hasEvidence | Boolean | Y | 근거로 쓸 결과가 있으면 true. 벡터 유사도 0.4 이상 / 키워드·벡터 양쪽에 걸린 결과 / 질문의 약 이름과 같은 약을 키워드로 찾음. 키워드만 쓸 때(NAME·임베딩 실패)는 핵심어(약 이름·성분명·확장한 효능 용어)가 맞은 결과가 있어야 true (12/18 임시 기준) |
| results[].chunkId | Long | Y | 문서 조각 ID. 답변 근거 검증(AI ③)에서 씀 |
| results[].itemSeq | String | Y | 품목기준코드 |
| results[].itemName | String | Y | 허가 품목명 |
| results[].etcOtc | String | Y | `ETC` / `OTC` |
| results[].sourceType | String | Y | 원문 종류 |
| results[].sourceName | String | Y | 출처 이름. 답변에 그대로 표시 |
| results[].section | String | Y | 항목 |
| results[].content | String | Y | 조각 본문 (맥락 접두어 제외) |
| results[].score | Number | Y | 최종 점수 (리랭커 미사용이면 합산 점수) |
| results[].keywordScore | Number | N | 키워드 점수 `ts_rank(content_tsv, q, 1)` (실험용). BM25 대신 PostgreSQL 전문 검색 점수 (12/16 결정) |
| results[].vectorScore | Number | N | 벡터 유사도 (실험용) |
| results[].rerankScore | Number | N | 리랭커 점수 (실험용) |

### Status Code

| 상태 코드 | 설명 |
| --- | --- |
| 200 OK | 검색 완료 (결과 0개 포함) |
| 400 Bad Request | 요청 형식 오류 |
| 503 Service Unavailable | DB 연결 실패, 검색기 준비 전 (임베딩 API 실패는 200, 아래 예외 상황) |

### 예외 상황

| 상황 | 응답 코드 | errorCode | 처리 |
| --- | --- | --- | --- |
| query가 비었거나 500자 초과, topK 범위 밖 | 400 | INVALID_INPUT | 요청 확인 |
| 결과 없음·기준 점수 미달 | 200 | - | `hasEvidence: false`, `results` 빈 배열 |
| 임베딩 API 실패 | 200 | - | 키워드 검색 결과만 돌려주고 `searchTypeUsed`를 `NAME`으로 표시 |
| DB 연결 실패 | 503 | AI_UNAVAILABLE | 상담에서 "잠시 후 다시 시도해 주세요." |

### 확인 필요

- `hasEvidence` 기준 점수는 평가 데이터로 정한다 (김성은과 RAGAS 결과 보고 조정).
- (12/14 결정) 임베딩 모델은 `text-embedding-3-large`, API의 `dimensions=1536`으로 받아 `VECTOR(1536)`에 저장한다. 문서 조각과 검색어는 같은 모델·차원으로 임베딩한다.
- ~~상담에서 HTTP로 부를지, 내부 함수로 부를지 (김규리).~~ (12/18 결정) 상담 그래프는 내부 함수로 부른다. 증상 문의 필터는 `etcOtc: OTC` + `sections: [효능]`.
