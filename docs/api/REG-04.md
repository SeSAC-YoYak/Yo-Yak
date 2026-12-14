# REG-04

> 원본: 노션 'REG-04' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: DELETE
URL: /api/v1/registration-drafts/{draftId}
기능명: 임시 저장 취소
담당자: 유지수
분류: 약 등록
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | REG-04 |
| 기능 | 임시 저장 취소 |
| Method | DELETE |
| URL | `/api/v1/registration-drafts/{draftId}` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-010 [새로 등록]·[임시 저장 취소], SCR-012 상단 [임시 저장 취소] |
| 호출 시점 | 버튼을 누를 때 |
| 인증 | 필요 (작성자만) |
| 관련 요구사항 | REQ-012 |
| 설명 | 작성 중 등록 행을 지운다. 등록 완료(MED-02), 보관 만료, 탈퇴 때는 서버가 따로 지운다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| draftId | Long | Y | 작성 중 등록 ID |

### Response Body

```json
{ "success": true, "message": "임시 저장을 지웠어요.", "data": null }
```

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 삭제 완료 | - | - |
| 403 Forbidden | 다른 사용자가 작성한 건 | FORBIDDEN | 접근 권한이 없습니다. |
| 404 Not Found | 없거나 이미 만료된 건 | DRAFT_NOT_FOUND | 임시 저장된 내용이 없어요. |
