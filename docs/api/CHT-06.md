# CHT-06

> 원본: 노션 'CHT-06' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /ai/v1/chat
기능명: 상담 답변 생성 (서버 간)
담당자: 김규리
분류: 상담
상태: 시작전
인증: 서버 간

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | CHT-06 |
| 기능 | 상담 답변 생성 (메인 서버 → AI 서버) |
| Method | POST |
| URL | `/ai/v1/chat` |
| 서버 | AI 서버 (FastAPI) `routers/chat.py`, `graph/` |
| 호출 주체 | 메인 서버 (CHT-02) |
| 인증 | 서버 간 호출 |
| 관련 요구사항 | REQ-028~036, REQ-039~040(Should) / NFR-001, NFR-005, NFR-007 |
| 설명 | 사용자 문장을 마스킹한 뒤 상담 그래프를 실행한다. 순서는 ① 마스킹 → ② 위험 증상·답변 범위 확인(GRD-01) → ③ 의도 분류·주제 확인 → ④ 질문 분해·경로 선택(그래프 SAF-01·SAF-03 / 문서 SRC-01 / 내 기록 context) → ⑤ 답변 생성 → ⑥ 문장별 근거 검증(GRD-02)이다. 저장이 필요한 요청은 `actionCard`로만 돌려주고 DB에 직접 쓰지 않는다. Langfuse에는 마스킹된 입력만 남긴다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Internal-Api-Key | `{internalApiKey}` | Y | 서버 간 호출 키 |
| Content-Type | multipart/form-data | Y | `payload`(JSON) + `image`(선택) |

### Request Body (multipart `payload`)

```json
{
  "sessionId": 120,
  "topic": "COMBINATION",
  "content": "이 약이랑 감기약 같이 먹어도 돼?",
  "history": [
    { "role": "ASSISTANT", "content": "같이 먹을 약 이름을 알려주세요." }
  ],
  "context": {
    "now": "2026-12-21T13:20:00+09:00",
    "profile": {
      "birthDate": "1954-03-02",
      "isPregnant": false,
      "isLactating": false,
      "diseaseCodes": ["HYPERTENSION"],
      "drugAllergies": [{ "inputName": "페니실린", "ingredientCode": "D000123", "atcCode": "J01C" }]
    },
    "medications": [
      {
        "medicationId": 31,
        "itemSeq": "200000001",
        "displayName": "○○정",
        "medicationType": "PRESCRIPTION",
        "prescriptionName": "감기약",
        "doseAmount": 1,
        "doseUnit": "정",
        "dailyFrequency": 3,
        "durationType": "CUSTOM",
        "schedules": [{ "timingType": "AFTER_MEAL", "slotType": "LUNCH", "offsetMinutes": 30 }]
      }
    ],
    "todayDoses": [
      { "doseRecordId": 9020, "medicationId": 31, "slotId": 88, "slotType": "LUNCH", "doseStatus": "REMINDING", "takenAt": null, "doseAmount": 1, "doseUnit": "정" }
    ],
    "yesterdayDoses": []
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| content | String | Y | 사용자 원문. AI 서버가 `clients/` 공통 모듈에서 마스킹 |
| history[] | Object[] | Y | 최근 메시지 (최대 10개, 마스킹된 텍스트) |
| context.profile | Object | Y | SAF-01 profile과 같은 구조 |
| context.medications[] | Object[] | Y | ACTIVE 약 (영양제 포함) |
| context.todayDoses / yesterdayDoses | Object[] | Y | 말로 복용 체크·정정, 추가 복용 계산에 씀 |
| context.lastAction | Object | N | 직전 확인 카드가 거절·만료됐으면 `{ actionType, actionStatus }` (REJECTED / EXPIRED). AI가 이어서 다시 물을 수 있게 넘긴다 (12/14 결정) |
| image | File | N | 약 상자 사진. 인식 후 폐기 |

### Response Body

```json
{
  "success": true,
  "message": "답변했어요.",
  "data": {
    "maskedContent": "이 약이랑 감기약 같이 먹어도 돼?",
    "intent": "COMBINATION_CHECK",
    "responseType": "ANSWER",
    "content": "지금 드시는 ○○정과 △△콜드정에는 같은 성분이 들어 있어요. 참고 정보이니 약사에게 확인하세요.",
    "sources": [{ "itemSeq": "200000001", "itemName": "○○정", "sourceName": "식약처 DUR 성분정보", "section": "성분" }],
    "cards": [],
    "actionCard": null,
    "traceId": "8b82c496965aacf3468b183af98d78af"
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| maskedContent | String | Y | 마스킹된 사용자 문장. 메인 서버는 이 값만 저장 |
| intent | String | Y | 분류된 의도 (`chat_message.intent`) |
| responseType | String | Y | CHT-02와 같은 값 |
| content / sources / cards | - | Y | CHT-02 reply와 같은 구조 |
| actionCard | Object | N | 확인 카드 (12/14 회의 결정, 이름 `proposedAction` → `actionCard`). `{ actionType, medicationId, payload, warnings }`. 한 답변에 최대 1장: 요청이 여럿이면 첫 요청만 카드로 내고 나머지는 이어서 묻는다. actionType은 RECORD_DOSE / CORRECT_DOSE / UPDATE_MEDICATION / STOP_MEDICATION (REGISTER_MEDICATION은 Could). `medicationId`는 대상 약이고, 회차·복용 시간 같은 나머지 대상은 `payload`에 넣는다. `payload`는 종류별 구조로 바뀌기 전(`before`)·후(`after`) 값을 담는다(저장값 = 표시값). 카드 문구는 AI가 쓰지 않고 메인 서버가 종류별 문구 틀로 만든다. `warnings`는 카드에 보여줄 주의(예: 하루 최대 용량에 가까움). 메인 서버가 `chat_action`(PENDING)으로 저장하고 actionId를 붙여 프론트에 전달. REGISTER_MEDICATION이면 상담에서 SAF-01로 확인한 itemSeq 목록을 payload에 담고, 메인 서버가 이것으로 확인 토큰을 발급해 함께 저장한다. 안전 확인에 실패했으면 등록 카드를 만들지 않는다 (12/9 결정) |
| traceId | String | N | Langfuse 추적 ID. 앞에 붙는 말 없이 영문 소문자·숫자 32자리. Langfuse 키가 없으면 null |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 처리 |
| --- | --- | --- | --- |
| 200 OK | 답변 (거절·119·근거 없음 포함) | - | - |
| 400 Bad Request | payload 형식 오류 | INVALID_INPUT | 요청 확인 |
| 401 Unauthorized | 서버 간 키 없음·불일치 | - | - |
| 503 Service Unavailable | OpenAI 실패, 10초 초과 (사진이 있는 메시지는 20초, 12/9 결정) | AI_UNAVAILABLE | 메인 서버는 "잠시 후 다시 시도해 주세요." |

### 확인 필요

- `payload` 종류별 필드(4종)를 확정해 CHT-04와 맞춘다 (정종일). 형식은 종류별 before·after 구조로 정해짐 (12/14).
- `warnings`를 AI가 만들지 메인 서버가 만들지.
- 약·회차를 확실히 고르지 못할 때 카드를 내지 않고 되물을지, 후보를 담을지.
- 증상 문의 답변 범위 (정책정의서 9번 미정, 김성은과 결정).
- (12/11 결정) 서버 간 인증 헤더는 `X-Internal-Api-Key`, 키 값은 환경변수 `INTERNAL_API_KEY`. 키가 없거나 틀리면 401 `INTERNAL_KEY_INVALID`.
