# CHT-02

> 원본: 노션 'CHT-02' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/chat/sessions/{sessionId}/messages
기능명: 상담 메시지 보내기
담당자: 김규리
분류: 상담
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | CHT-02 |
| 기능 | 상담 메시지 보내기 |
| Method | POST |
| URL | `/api/v1/chat/sessions/{sessionId}/messages` → CHT-06 `/ai/v1/chat` |
| 서버 | 메인 서버 (맥락을 채워 AI 서버 호출, 메시지·확인 카드 저장) |
| 사용 화면 | SCR-030 상담 |
| 호출 시점 | [보내기]를 누를 때 (사진 첨부 포함) |
| 인증 | 필요 (세션 주인만) |
| 관련 요구사항 | REQ-028~036, REQ-037, REQ-038 / NFR-001, NFR-005, NFR-007 |
| 설명 | 사용자 메시지를 AI 서버에 보내 답변을 받는다. 메인 서버는 먹는 약·건강 정보·오늘 복용 기록을 맥락으로 붙이고, 마스킹된 텍스트만 `chat_message`에 저장한다. 기록·수정·중단·등록은 바로 저장하지 않고 확인 카드(`chat_action`, PENDING)로 돌려준다. 사진은 인식에만 쓰고 저장하지 않는다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | multipart/form-data | Y | 사진이 없어도 같은 형식 |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| sessionId | Long | Y | 상담 세션 ID |

### Request Body (multipart)

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| content | String | Y | 사용자 입력 1~500자 |
| image | File | N | 약 상자 사진 (대화로 등록). JPG·PNG, 10MB, 1장 |

### Response Body

```json
{
  "success": true,
  "message": "답변했어요.",
  "data": {
    "userMessageId": 3301,
    "reply": {
      "messageId": 3302,
      "responseType": "ANSWER",
      "content": "지금 드시는 ○○정과 △△콜드정에는 같은 성분(아세트아미노펜)이 들어 있어요. 참고 정보이니 약사에게 확인하세요.",
      "sources": [
        { "itemSeq": "200000001", "itemName": "○○정", "sourceName": "식약처 DUR 성분정보", "section": "성분" }
      ],
      "cards": [
        { "cardType": "CHECK_RESULT", "warnings": [ { "warningType": "DUPLICATE_INGREDIENT", "title": "같은 성분이 있어요" } ] }
      ],
      "actionCard": null
    }
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| reply.responseType | String | Y | `ANSWER` / `NO_EVIDENCE` ("확인된 정보가 없어요. 약사에게 확인해 주세요") / `REFUSAL` (진단·용량 조절 거절) / `EMERGENCY` (119 안내) / `OFF_TOPIC` (주제 바꾸기 안내) / `ACTION_CARD` (확인 카드) |
| reply.content | String | Y | 답변 본문 (문장별 근거 검증을 거친 것) |
| reply.sources[] | Object[] | Y | 출처 태그 |
| [reply.cards](http://reply.cards)[].cardType | String | Y | `CHECK_RESULT` (확인 결과) / `ACTION` (확인 카드 [바꿀게요][아니야]) / `SUMMARY` (등록 요약 [오늘의 복약에 등록]) / `EMERGENCY` ([119 전화하기]) / `TOPIC_SWITCH` ([주제 바꾸기]) |
| reply.actionCard | Object | N | 확인 카드 (12/14 결정, 이름 `action` → `actionCard`). `{ actionId, actionType, medicationId, title, payload, warnings }` → CHT-04/05. 한 답변에 최대 1장. `title`은 메인 서버가 종류별 문구 틀에 DB 값을 채워 만든다. 버튼 문구는 actionType별로 다르다 (예: [기록할게요], [바꿀게요]) |
| reply.actionCard.actionType | String | Y | RECORD_DOSE / CORRECT_DOSE / UPDATE_MEDICATION / STOP_MEDICATION / REGISTER_MEDICATION(Could) |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 답변 (거절·119·근거 없음도 200) | - | - |
| 400 Bad Request | 내용 비었거나 500자 초과 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 400 Bad Request | 사진 형식·용량 오류 | INVALID_IMAGE | 사진 파일(JPG, PNG)만 올릴 수 있어요. |
| 403 Forbidden | 다른 사용자의 세션 | FORBIDDEN | 접근 권한이 없습니다. |
| 404 Not Found | 없는 세션 | CHAT_SESSION_NOT_FOUND | 상담을 다시 시작해 주세요. |
| 503 Service Unavailable | AI 서버·OpenAI 실패, 10초 초과 (사진이 있는 메시지는 20초, 12/9 결정) | AI_UNAVAILABLE | 잠시 후 다시 시도해 주세요. |
- 503일 때도 사용자 메시지는 저장하지 않는다 (마스킹 결과를 받지 못했으므로).
