# SAF-03

> 원본: 노션 'SAF-03' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /ai/v1/alcohol-cautions
기능명: 음주 주의 조회
담당자: 한수민
분류: 안전 확인
상태: 시작전
인증: 서버 간

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | SAF-03 |
| 기능 | 음주 주의 조회 |
| Method | POST |
| URL | `/ai/v1/alcohol-cautions` |
| 서버 | AI 서버 (FastAPI) `routers/safety_check.py` |
| 호출 주체 | AI 서버 내부 (상담 음주 질문, 김규리) |
| 사용 화면 | AI 약 상담 - "술 한잔해도 돼?" |
| 호출 시점 | 상담에서 음주 질문으로 분류됐을 때 |
| 인증 | 서버 간 호출 |
| 관련 요구사항 | REQ-036, REQ-073 |
| 설명 | 먹는 약마다 주의사항에서 뽑아 둔 음주 주의 문장을 출처와 함께 돌려준다. 문장이 없는 약은 따로 표시해 상담에서 "확인된 정보가 없어요"로 답하게 한다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Internal-Api-Key | `{internalApiKey}` | Y | 서버 간 호출 키 (AI 서버 내부 함수 호출이면 생략) |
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
  "itemSeqs": ["200000001", "200000002"]
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| itemSeqs | String[] | Y | 먹는 약(ACTIVE)의 품목기준코드. 1개 이상 |

### Response Body

```json
{
  "success": true,
  "message": "확인을 마쳤어요.",
  "data": {
    "items": [
      {
        "itemSeq": "200000001",
        "itemName": "○○정",
        "hasCaution": true,
        "sentences": [
          {
            "text": "매일 세 잔 이상 정기적으로 술을 마시는 사람이 이 약을 복용해야 할 경우 반드시 의사 또는 약사와 상의한다.",
            "sourceField": "atpn",
            "sourceName": "식약처 의약품개요정보(e약은요)"
          }
        ]
      },
      {
        "itemSeq": "200000002",
        "itemName": "△△정",
        "hasCaution": false,
        "sentences": []
      }
    ]
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| items[].itemSeq | String | Y | 품목기준코드 |
| items[].itemName | String | Y | 허가 품목명 |
| items[].hasCaution | Boolean | Y | 음주 주의 문장이 있으면 true. false면 "확인된 정보가 없어요" |
| items[].sentences[].text | String | Y | 근거 문장 원문 (`drug_caution.sentence`) |
| items[].sentences[].sourceField | String | Y | `atpn` / `intrc` / `NB_DOC` |
| items[].sentences[].sourceName | String | Y | 출처 이름 |
- `hasCaution: false`는 '술과 문제가 없다'는 뜻이 아니라 '확인된 정보가 없다'는 뜻이다. 상담 답변에서 "마셔도 돼요"로 바꾸지 않는다.
- (12/28 결정) 시연 약과 많이 쓰는 약부터 음주 주의 문장을 뽑아 검수한다. 검수하지 않은 약은 `hasCaution: false`로 돌려주고 "확인된 정보가 없어요"로 안내한다.

### Status Code

| 상태 코드 | 설명 |
| --- | --- |
| 200 OK | 조회 완료 |
| 400 Bad Request | 요청 형식 오류 |
| 503 Service Unavailable | DB 연결 실패 |

### 예외 상황

| 상황 | 응답 코드 | errorCode | 처리 |
| --- | --- | --- | --- |
| itemSeqs가 비었음 | 400 | INVALID_INPUT | 요청 확인 |
| DB에 없는 약 | 200 | - | 해당 약은 `hasCaution: false`, 이름은 null |
| DB 연결 실패 | 503 | AI_UNAVAILABLE | 상담에서 "잠시 후 다시 시도해 주세요." |

### 확인 필요

- 상담(AI ①)이 HTTP로 부를지, AI 서버 안에서 서비스 함수로 바로 부를지 (김규리). 함수 호출이면 입출력 모델만 이 명세를 따른다.
