# DRW-03

> 원본: 노션 'DRW-03' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/supplements/summary
기능명: 영양제 탭 요약
담당자: 유지수
분류: 약 서랍
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | DRW-03 |
| 기능 | 영양제 탭 요약 |
| Method | GET |
| URL | `/api/v1/supplements/summary` → SUP-01 `/ai/v1/supplements/check` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-040 약 서랍 - 영양제 탭 |
| 호출 시점 | 영양제 탭을 열 때 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-046, REQ-047, REQ-048 |
| 설명 | 메인 서버가 ACTIVE 영양제(품목보고번호), 먹는 약, 등록된 식품 알레르기를 DB에서 채워 SUP-01을 부르고 결과를 돌려준다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Response Body

SUP-01 응답의 `data`를 그대로 돌려준다 (`nutrientTotals`, `drugCautions`, `rawMaterialAllergies`, `unparsedProducts`, `notice`). 필드 설명은 SUP-01 참고.

```json
{
  "success": true,
  "message": "확인을 마쳤어요.",
  "data": {
    "nutrientTotals": [],
    "drugCautions": [],
    "rawMaterialAllergies": [],
    "unparsedProducts": [],
    "notice": "참고 정보예요. 최종 판단은 약사에게 확인하세요."
  }
}
```

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 (영양제 없으면 빈 배열, AI 호출 안 함) | - | - |
| 503 Service Unavailable | AI 서버 실패 | AI_UNAVAILABLE | 잠시 후 다시 시도해 주세요. |
