# CHT-04

> 원본: 노션 'CHT-04' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/chat/actions/{actionId}/confirm
기능명: 확인 카드 확인 (저장 반영)
담당자: 김규리
분류: 상담
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | CHT-04 |
| 기능 | 확인 카드 확인 (저장 반영) |
| Method | POST |
| URL | `/api/v1/chat/actions/{actionId}/confirm` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-030 상담 - 확인 카드 [바꿀게요], 요약 카드 [오늘의 복약에 등록] |
| 호출 시점 | 사용자가 확인 버튼을 누를 때 |
| 인증 | 필요 (카드 주인만) |
| 관련 요구사항 | REQ-032, REQ-033, REQ-035 (12/14: 부작용 기록 카드 없음) |
| 설명 | AI가 제안한 저장 작업을 실제 데이터에 반영하고 카드를 CONFIRMED로 바꾼다. 반영은 기존 서비스를 그대로 쓴다: 등록은 MED-02, 복용 기록은 SLT-02·DOS-02, 정정은 DOS-01과 같은 규칙이다. 카드에 보여준 내용(`payload`)과 사용자가 카드에서 고친 값(`edits`)만 반영한다 (12/14 결정). |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| actionId | Long | Y | 확인 카드 ID |

### Request Body

```json
{ "durationType": "THREE_DAYS", "takenNow": true }
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| durationType | String | N | REGISTER_MEDICATION에서 기간을 카드에서 고른 경우만 (TODAY / THREE_DAYS / CUSTOM / CONTINUOUS / AS_NEEDED, 12/9 결정: 약 등록과 같은 5개) |
| customDays | Integer | N | CUSTOM일 때 1~90 |
| takenNow | Boolean | N | 대화로 등록의 "지금 드셨어요?" 답. true면 첫 복용 기록을 함께 남김 |
| edits | Object | N | 사용자가 카드에서 고친 값 (12/14 결정: 시간·용량 등). `payload.after`와 같은 구조. 고친 값도 반영 전에 같은 검사(허가 용법, 하루 최대 용량 등)를 한다 |

### actionType별 반영

| actionType | 반영 내용 | 쓰는 서비스 |
| --- | --- | --- |
| REGISTER_MEDICATION | (Could) 약 상자 사진으로 등록 (registrationChannel CHAT). 상담에서 한 안전 확인 결과로 발급한 확인 토큰을 카드에 담아 MED-02와 같은 규칙으로 검사 (12/9 결정) | MED-02 |
| RECORD_DOSE | "점심 약 먹었어" → 해당 회차 TAKEN (checkedVia CHAT) | SLT-02 / DOS-02 |
| CORRECT_DOSE | "어제 저녁 약 깜빡했어" → 먹었어요 ↔ 못 먹었어요 정정 (전날 기록까지, 12/9 결정) | DOS-01 규칙 |
| UPDATE_MEDICATION | 복용 시간·기간·용량 변경, 남은 회차·알림 다시 만듦. 일반의약품은 허가 용법 범위 안만 | 약·일정 서비스 (정종일) |
| STOP_MEDICATION | STOPPED + `stopped_at`, 남은 알림 중지 | 약·일정 서비스 (정종일) |

### 반영 전 다시 검사 (12/14 결정)

카드에 저장된 바뀌기 전(`payload.before`) 값과 지금 DB 값을 비교한다. 아래 경우는 모두 반영하지 않고 404 `ACTION_NOT_FOUND`로 돌려준다.

- 카드를 만든 뒤 그 회차가 미복용(MISSED)으로 처리됨
- 카드를 만든 뒤 약이 중단·삭제됨
- 바뀌기 전 값이 지금 DB 값과 다름 (다른 화면에서 이미 바꿈)

### 만료 (12/14 결정)

PENDING 카드는 다음 중 먼저 오는 때 EXPIRED가 된다.

- 사용자가 상담(세션)을 나감
- 같은 세션에서 새 확인 카드가 나옴 (이전 카드 만료)
- 나가지 않아도 카드를 만든 지 10분이 지남

만료 시각은 저장하지 않고 `created_at` + 10분으로 계산한다. 배치가 주기적으로 지난 카드를 EXPIRED로 바꾼다. 만료된 카드를 확인하면 409 `ACTION_ALREADY_DECIDED`.

### Response Body

```json
{
  "success": true,
  "message": "기록했어요.",
  "data": {
    "actionId": 77,
    "actionType": "RECORD_DOSE",
    "actionStatus": "CONFIRMED",
    "result": { "doseRecordIds": [9020, 9021], "medicationIds": [] }
  }
}
```

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 반영 완료 | - | - |
| 400 Bad Request | 허가 용법 초과(일반의약품 용량 변경) | DOSAGE_LIMIT_EXCEEDED | 허가된 용법을 넘었어요. 약사에게 먼저 확인해 주세요. |
| 400 Bad Request | 등록할 약이 DB에 없음 | DRUG_NOT_CONFIRMED | 의약품 정보에서 찾지 못했어요. 약사에게 확인해 주세요. |
| 403 Forbidden | 다른 사용자의 카드 | FORBIDDEN | 접근 권한이 없습니다. |
| 404 Not Found | 없는 카드, 또는 카드를 만든 뒤 대상이 바뀜 (미복용 처리, 약 중단·삭제, 바뀌기 전 값 불일치, 12/14 결정) | ACTION_NOT_FOUND | 내용을 찾을 수 없어요. |
| 409 Conflict | 이미 확인·거절·만료된 카드 | ACTION_ALREADY_DECIDED | 이미 처리했어요. |
| 409 Conflict | 이미 기록된 복용 | ALREADY_RECORDED | 이미 기록했어요. |

### 확인 필요

- (12/14 결정) 만료: 세션을 나가거나 새 카드가 나오거나 10분이 지나면 EXPIRED (위 '만료' 참고).
- 사용자가 상담을 나간 것을 서버가 어떻게 알지 (예: 새 세션 시작 때 이전 세션 카드 만료, 화면 이탈 알림 API).
- 10분이 지났지만 배치가 아직 돌기 전에 [확인]을 누르면 반영되는 틈: [확인] 때도 10분을 검사할지.
- `edits`로 고칠 수 있는 항목을 종류별로 확정 (시간·용량 등).
- UPDATE·STOP을 위한 약·일정 서비스 메서드를 정종일과 맞춘다 (별도 공개 API는 만들지 않음).
