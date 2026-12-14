# REG-02

> 원본: 노션 'REG-02' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/registration-drafts
기능명: 작성 중 등록 조회
담당자: 유지수
분류: 약 등록
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | REG-02 |
| 기능 | 작성 중 등록 조회 |
| Method | GET |
| URL | `/api/v1/registration-drafts` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-010 약 추가하기 |
| 호출 시점 | 약 추가하기에 들어올 때 |
| 인증 | 필요 |
| 관련 요구사항 | REQ-012, REQ-062 |
| 설명 | 내가 작성하던 등록이 있는지 돌려준다. 작성자 계정 기준이라 보호자가 대신 등록하던 내용은 보호자에게만 보인다. 보관 시간이 지난 것은 돌려주지 않는다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Query Parameter

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| targetUserId | Long | N | 대신 등록 화면이면 부모님 ID. 없으면 본인 등록 건 |

### Response Body

```json
{
  "success": true,
  "message": "조회했어요.",
  "data": {
    "draft": {
      "draftId": 7,
      "targetUserId": 3,
      "targetUserName": "김순자",
      "draftSource": "ENVELOPE",
      "currentStep": "SCR-012",
      "draftJson": { "dispensedDate": "2026-12-21", "medications": [], "prescriptionName": "감기약" },
      "updatedAt": "2026-12-21T10:12:00+09:00",
      "expiresAt": "2026-12-21T11:12:00+09:00"
    }
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| draft | Object | N | 없으면 null → 바로 등록 방법 선택 |
| draft.draftSource | String | Y | ENVELOPE / SEARCH |
| draft.currentStep | String | Y | 이어서 할 화면 ID |
| draft.draftJson | Object | Y | 마스킹된 인식 결과와 입력값 (구조는 프론트가 정하고 서버는 그대로 보관) |
| draft.expiresAt | String (datetime) | Y | 보관 만료 시각 |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 (없으면 draft null) | - | - |
| 403 Forbidden | 연결되지 않은 targetUserId | GUARDIAN_NOT_CONNECTED | 접근 권한이 없습니다. |

### 확인 필요

- (12/9 결정) 보관 시간은 마지막 저장부터 1시간이고, 약봉투 확인(SCR-012)부터 복용 시간·기간(SCR-016)까지 어느 단계에서든 이어서 할 수 있다. `draftJson` 형식은 REG-03 참고.
- 등록 전 확인(SCR-015) 이후 단계에서 이어서 하면 확인 토큰(30분)이 만료됐을 수 있어 REG-07을 다시 부른다.
