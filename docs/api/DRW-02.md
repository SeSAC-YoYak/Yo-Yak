# DRW-02

> 원본: 노션 'DRW-02' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/medications/{medicationId}
기능명: 약 상세 조회
담당자: 유지수
분류: 약 서랍
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | DRW-02 |
| 기능 | 약 상세 조회 |
| Method | GET |
| URL | `/api/v1/medications/{medicationId}` |
| 서버 | 메인 서버 (약 정보는 DRG-01, 음주·함께 먹는 약은 SAF-02 호출) |
| 사용 화면 | SCR-041 약 상세 |
| 호출 시점 | 약 카드를 누를 때 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-045 |
| 설명 | 등록 정보(경로·조제일·일수·복용법·남은 기간)와 효능·주의사항(출처), 음주 주의, 함께 먹는 약 확인 결과를 돌려준다. 약봉투 사진은 저장하지 않으므로 없다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| medicationId | Long | Y | 내 약 ID |

### Response Body

```json
{
  "success": true,
  "message": "조회했어요.",
  "data": {
    "medicationId": 31,
    "medicationType": "PRESCRIPTION",
    "displayName": "○○정",
    "prescriptionName": "감기약",
    "registrationChannel": "ENVELOPE",
    "isRegisteredByGuardian": false,
    "dispensedDate": "2026-12-21",
    "totalDays": 3,
    "doseText": "1회 1정 · 하루 3번 · 식후 30분",
    "startDate": "2026-12-21",
    "endDate": "2026-12-23",
    "remainingDays": 2,
    "info": {
      "efficacy": "...",
      "caution": "...",
      "sourceName": "식약처 의약품 제품 허가정보"
    },
    "alcoholCaution": { "hasCaution": true, "sentence": "...", "sourceName": "식약처 의약품 제품 허가정보" },
    "withOtherMedications": [
      { "warningType": "DUPLICATE_INGREDIENT", "relatedMedicationId": 35, "relatedName": "○○콜드정", "detail": "아세트아미노펜" }
    ]
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| info | Object | N | DRG-01 문서. 일반의약품은 e약은요, 처방약은 허가정보. 없으면 "확인된 정보가 없어요" |
| alcoholCaution | Object | Y | 음주 주의. 문장이 없으면 hasCaution false |
| withOtherMedications[] | Object[] | Y | 함께 먹는 약 확인 결과 (SAF-02). 없으면 빈 배열 → "함께 먹는 약과 확인된 문제가 없어요"가 아니라 "확인된 정보가 없어요" |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 (AI 서버 실패 시 info·withOtherMedications만 null) | - | - |
| 403 Forbidden | 다른 사용자의 약 | FORBIDDEN | 접근 권한이 없습니다. |
| 404 Not Found | 없는 약 | MEDICATION_NOT_FOUND | 약 정보를 찾을 수 없습니다. |
