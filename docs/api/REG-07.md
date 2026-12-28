# REG-07

> 원본: 노션 'REG-07' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: POST
URL: /api/v1/medications/safety-check
기능명: 등록 전 확인 (메인)
담당자: 유지수
분류: 약 등록
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | REG-07 |
| 기능 | 등록 전 확인 (메인 서버 창구) |
| Method | POST |
| URL | `/api/v1/medications/safety-check` → SAF-01 `/ai/v1/safety-check` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-015 등록 전 확인 |
| 호출 시점 | SCR-012·014에서 [다음]을 누른 뒤 등록 전 확인 화면에 들어갈 때 |
| 인증 | 필요 (본인 또는 연결된 보호자) |
| 관련 요구사항 | REQ-016 |
| 설명 | 프론트는 등록할 약만 보낸다. 메인 서버가 등록 대상의 건강 정보(생년월일, 임신·수유, 질환, 약 알레르기)와 지금 먹는 약(ACTIVE 처방약·일반의약품)을 DB에서 채워 SAF-01을 부르고, 결과에 확인 토큰(`safetyCheckToken`)을 붙여 돌려준다. 결과는 저장하지 않고, 토큰에 확인한 등록 대상·약 목록·발급 시각을 서버 키로 서명해 담는다. 저장(MED-02)은 이 토큰과 같은 대상·같은 약일 때만 받는다. 안전 확인을 하지 못하면 토큰을 발급하지 않아 등록할 수 없다 (12/9 결정). SAF-01 결과에 확인하지 못한 약(uncheckedItems: DB에 없는 약, 성분 정보가 없는 약, 연결을 확정하지 못해 보류한 성분이 든 약)이 하나라도 있으면 토큰을 발급하지 않아 등록할 수 없다 (12/11 결정, 12/28 범위 변경). |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Request Body

```json
{
  "targetUserId": null,
  "candidateItemSeqs": ["200000003", "200000005"]
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| targetUserId | Long | N | 대신 등록이면 부모님 ID |
| candidateItemSeqs | String[] | Y | 등록할 약의 품목기준코드. 1개 이상 |

### Response Body

SAF-01 응답의 `data`를 그대로 돌려준다 (`hasWarning`, `results[].warnings[]`, `results[].notices[]`, `uncheckedItems`, `uncheckedChecks`, `notice`). 필드 설명은 SAF-01 참고. 메인 서버가 아래 두 필드를 더한다.

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| safetyCheckToken | String | Y | 확인한 등록 대상·약 목록(itemSeq 정렬)·발급 시각을 서명한 값. MED-02·DRW-05에 그대로 보냄. uncheckedItems가 있으면 null (12/11) |
| tokenExpiresAt | String (datetime) | Y | 발급 후 30분 |

```json
{
  "success": true,
  "message": "확인을 마쳤어요.",
  "data": {
    "hasWarning": true,
    "results": [ { "itemSeq": "200000003", "itemName": "○○콜드정", "checked": true, "warnings": [], "notices": [] } ],
    "uncheckedItems": [],
    "uncheckedChecks": [],
    "notice": "참고 정보예요. 최종 판단은 약사에게 확인하세요.",
    "safetyCheckToken": "eyJ0YXJnZXQiOjMs...",
    "tokenExpiresAt": "2026-12-21T10:50:00+09:00"
  }
}
```

- 화면 색: 병용금기·같은 성분은 빨강, 알레르기·질환·연령·임부·수유는 주황, 없으면 초록 (SCR-015). 경고가 있어도 [확인했어요]를 누르면 등록할 수 있다.
- 경고가 없어도 `notices`가 있으면 초록만 보여주지 않고 안내 문구를 함께 보여준다 (12/28 추가). 안내가 있어도 등록할 수 있다.

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 확인 완료 | - | - |
| 400 Bad Request | candidateItemSeqs 비었음 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 403 Forbidden | 연결되지 않은 targetUserId | GUARDIAN_NOT_CONNECTED | 접근 권한이 없습니다. |
| 503 Service Unavailable | AI 서버 실패 | AI_UNAVAILABLE | 지금은 확인하지 못했어요. 다시 시도해 주세요. |
