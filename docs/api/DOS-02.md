# DOS-02

> 원본: 노션 'DOS-02' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/medications/{medicationId}/doses
기능명: 필요할 때만 약 복용 기록
담당자: jongil J
분류: 복용 기록
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | DOS-02 |
| 기능 | 필요할 때만 약 복용 기록 |
| Method | POST |
| URL | `/api/v1/medications/{medicationId}/doses` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-020 오늘, SCR-040 약 서랍 (약 카드) |
| 호출 시점 | '필요할 때만' 약을 먹었다고 기록할 때 |
| 인증 | 필요 (본인 약만) |
| 관련 요구사항 | REQ-018 |
| 설명 | 일정·알림이 없는 '필요할 때만'(AS_NEEDED) 약의 복용을 회차 없이 TAKEN으로 기록한다. 기록한 양은 오늘 복용량과 하루 최대 용량 비교에 반영된다. 상담에서 말로 기록할 때는 확인 카드(CHT-04)를 거친다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| medicationId | Long | Y | 내 약 ID |

### Request Body

```json
{
  "takenAt": "2026-12-21T15:10:00+09:00",
  "doseAmount": 1,
  "checkedVia": "DRAWER"
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| takenAt | String (datetime) | N | 없으면 지금 |
| doseAmount | Number | N | 없으면 약의 1회 복용량 |
| checkedVia | String | Y | `DRAWER` / `TODAY` |

### Response Body

```json
{
  "success": true,
  "message": "기록했어요.",
  "data": { "doseRecordId": 9105, "takenTodayCount": 1 }
}
```

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 201 Created | 기록 완료 | - | - |
| 400 Bad Request | AS_NEEDED가 아닌 약 | NOT_AS_NEEDED | 일정이 있는 약은 체크리스트에서 기록해 주세요. |
| 400 Bad Request | 미래 시각, 약 시작일보다 앞선 시각, 복용량 0 이하, 복용량 자릿수 초과(정수 4자리·소수 2자리까지), 복용 중이 아닌 약 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 403 Forbidden | 다른 사용자의 약 | FORBIDDEN | 접근 권한이 없습니다. |
| 404 Not Found | 없는 약 | MEDICATION_NOT_FOUND | 약 정보를 찾을 수 없습니다. |
