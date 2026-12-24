# REG-01

> 원본: 노션 'REG-01' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/prescriptions/recognize
기능명: 약봉투 사진 인식
담당자: 유지수
분류: 약 등록
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | REG-01 |
| 기능 | 약봉투 사진 인식 |
| Method | POST |
| URL | `/api/v1/prescriptions/recognize` (메인) → `/ai/v1/prescriptions/recognize` (AI 서버) |
| 서버 | 메인 서버가 사진을 받아 AI 서버로 바로 전달 |
| 사용 화면 | SCR-011 약봉투 사진 올리기 → SCR-012 약봉투 확인 |
| 호출 시점 | [읽기]를 누를 때 |
| 인증 | 필요 (본인 또는 연결된 보호자) |
| 관련 요구사항 | REQ-009, REQ-010, REQ-011, REQ-012 / NFR-001, NFR-002, NFR-008 |
| 설명 | 약봉투 사진 1장에서 조제일자, 약 이름, 용량, 1회 투약량, 하루 횟수, 투약 일수, 복용 시점을 읽고 의약품 DB와 대조해 이름을 보정한다. 프론트는 약 표 부분만 잘라 미리보기에서 확인·가린 사진만 올리고(SCR-011), 원본은 올리지 않는다. 사진은 인식에만 쓰고 어디에도 저장하지 않는다. 인식 결과(텍스트)는 작성 중 등록으로 바로 저장해 앱을 닫아도 이어서 할 수 있게 한다. 일정은 만들지 않는다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | multipart/form-data | Y |  |

### Request Body (multipart)

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| image | File | Y | 약 표 부분만 잘라 가린 사진. JPG·PNG, 10MB 이하, 1장 |
| targetUserId | Long | N | 대신 등록이면 부모님 ID |

### Response Body

```json
{
  "success": true,
  "message": "약 정보를 읽었어요.",
  "data": {
    "draftId": 7,
    "dispensedDate": "2026-12-21",
    "medications": [
      {
        "tempId": "m1",
        "recognizedName": "○○정5mg",
        "nameStatus": "CORRECTED",
        "itemSeq": "200000001",
        "itemName": "○○정5밀리그램(○○염)",
        "candidates": [
          { "itemSeq": "200000001", "itemName": "○○정5밀리그램(○○염)", "similarity": 0.91 }
        ],
        "doseAmount": 1,
        "doseUnit": "정",
        "dailyFrequency": 3,
        "totalDays": 3,
        "timings": [
          { "timingType": "AFTER_MEAL", "slotType": "BREAKFAST", "offsetMinutes": 30 },
          { "timingType": "AFTER_MEAL", "slotType": "LUNCH", "offsetMinutes": 30 },
          { "timingType": "AFTER_MEAL", "slotType": "DINNER", "offsetMinutes": 30 }
        ]
      }
    ]
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| draftId | Long | Y | 인식 결과를 담은 작성 중 등록 ID (REG-02~04, MED-02에서 씀) |
| dispensedDate | String (date) | N | 조제일자. 못 읽으면 null |
| medications[].recognizedName | String | Y | 약봉투 표기 원문 |
| medications[].nameStatus | String | Y | `MATCHED` (그대로 찾음) / `CORRECTED` ('이름 고침', 사용자 확인 필요) / `NOT_FOUND` ('확인 필요', 고치기 전 등록 불가) |
| medications[].itemSeq / itemName | String | N | 대조 결과. NOT_FOUND면 null |
| medications[].candidates[] | Object[] | Y | 비슷한 이름 후보 (최대 3개) |
| medications[].timings[] | Object[] | Y | 약봉투 용법에서 읽은 복용 시점 (복용 시간 화면 기본값) |

### AI 서버 연동 (`POST /ai/v1/prescriptions/recognize`)

- 메인 서버는 받은 파일을 저장하지 않고 같은 multipart(`image`)로 전달한다. 헤더 `X-Internal-Api-Key`.
- AI 서버 응답은 위 `data`에서 `draftId`만 빠진 구조다. 인식 결과 형식(Structured Outputs)에는 환자 이름 칸을 두지 않고, 저장 전에 응답 텍스트에 마스킹(이름·주민번호·연락처·병원명)을 다시 적용한다. Langfuse에는 마스킹한 텍스트만 남긴다.
- 메인·AI 서버 모두 사진을 메모리에서만 다루고 파일·S3·임시 폴더에 쓰지 않는다. 요청 본문은 에러 로그·Nginx 기록에 남기지 않는다 (NFR-002).
- 응답 목표 20초 (NFR-008). 메인 서버가 AI 서버를 기다리는 제한 시간은 25초다. AI 서버의 OpenAI 호출 제한 20초에 사진 정리·DB 대조 시간을 더한 값이다 (12/23, 실제 약봉투 사진 측정 기준).

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 인식 성공 | - | - |
| 400 Bad Request | JPG·PNG 아님, 10MB 초과, 2장 이상 | INVALID_IMAGE | 사진 파일(JPG, PNG)만 올릴 수 있어요. |
| 400 Bad Request | 약 이름을 하나도 못 읽음 | RECOGNITION_FAILED | 약 이름을 읽지 못했어요. 이름으로 검색해 주세요. |
| 403 Forbidden | 연결되지 않은 계정에 대신 등록 | GUARDIAN_NOT_CONNECTED | 접근 권한이 없습니다. |
| 503 Service Unavailable | AI 서버·OpenAI 실패, AI 서버 호출 25초 초과 | AI_UNAVAILABLE | 잠시 후 다시 시도해 주세요. |

### 확인 필요

- (12/11 결정) `INVALID_IMAGE`를 공통 errorCode에 추가했다 (Git 규칙/코드 컨벤션 8.1).
- 인식 직후 작성 중 등록을 만드는 방식으로 적었다. '앱을 닫을 때만 저장'은 서버가 알 수 없어서다.
