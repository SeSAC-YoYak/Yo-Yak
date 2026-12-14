# CHT-01

> 원본: 노션 'CHT-01' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/chat/sessions
기능명: 상담 시작 (질문 주제 선택)
담당자: 김규리
분류: 상담
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | CHT-01 |
| 기능 | 상담 시작 (질문 주제 선택) |
| Method | POST |
| URL | `/api/v1/chat/sessions` |
| 서버 | 메인 서버 (세션 저장) |
| 사용 화면 | SCR-030 상담 - 질문 주제 버튼 |
| 호출 시점 | 주제 버튼을 누를 때, [주제 바꾸기] 후 다른 주제를 고를 때 |
| 인증 | 필요 (본인만, 보호자는 부모님 상담 불가) |
| 관련 요구사항 | REQ-028 |
| 설명 | 질문 주제 하나로 상담 세션을 만든다. 주제를 고르기 전에는 입력창이 꺼져 있다. 세션은 마지막 메시지 + 1년 보관한다(`expires_at`). |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Request Body

```json
{ "topic": "COMBINATION" }
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| topic | String | Y | `MANAGE_MED` (약 등록·바꾸기·그만 먹기) / `RECORD_DOSE` (먹었어요 기록) / `COMBINATION` (같이 먹어도 돼요?) / `EXTRA_DOSE` (더 먹어도 돼요?) / `SYMPTOM` (몸이 안 좋아요) / `OTHER` (기타) |

### Response Body

```json
{
  "success": true,
  "message": "상담을 시작했어요.",
  "data": {
    "sessionId": 120,
    "topic": "COMBINATION",
    "greeting": "드시는 약 4개와 건강 정보를 알고 있어요. 같이 먹을 약 이름을 알려주세요.",
    "scopeNotice": "진단과 처방약 용량 조절은 답하지 않아요. 이름·연락처는 가리고 보내요.",
    "expiresAt": "2027-12-21T13:20:00+09:00"
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| sessionId | Long | Y | 상담 세션 ID |
| greeting | String | Y | 주제별 인사 문구 (먹는 약 개수 포함) |
| scopeNotice | String | Y | 답변 범위·개인정보 가림 안내 |
| expiresAt | String (datetime) | Y | 보관 만료 (메시지가 오가면 갱신) |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 201 Created | 세션 생성 | - | - |
| 400 Bad Request | 없는 주제 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 401 Unauthorized | 토큰 없음·불일치 | DEVICE_TOKEN_INVALID | 처음부터 다시 시작해 주세요. |

### 확인 필요

- 응급 관련 주제를 따로 둘지 (REQ-028 결정 필요). 지금은 어느 주제에서든 위험 증상이면 119 안내.
