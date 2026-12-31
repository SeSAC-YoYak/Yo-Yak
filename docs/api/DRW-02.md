# DRW-02

> 원본: 노션 'DRW-02' 페이지 · 2026-12-11 내보내기 사본, 12/30 SAF-02 협의·12/31 협의 내용 반영. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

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
    "medicationStatus": "ACTIVE",
    "info": {
      "efficacy": "...",
      "caution": "...",
      "sourceName": "식약처 의약품 제품 허가정보"
    },
    "alcoholCaution": { "hasCaution": true, "sentence": "...", "sourceName": "식약처 의약품 제품 허가정보" },
    "withOtherMedications": [
      { "warningType": "DUPLICATE_INGREDIENT", "relatedMedicationId": 35, "relatedName": "○○콜드정", "detail": "아세트아미노펜" }
    ],
    "uncheckedChecks": []
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| info | Object | N | DRG-01 문서. 일반의약품은 e약은요, 처방약은 허가정보. 없으면 "확인된 정보가 없어요" |
| alcoholCaution | Object | N | 음주 주의. 판단 기준은 아래 '음주 주의 판단 기준'. 확인하지 못했거나 AI 서버 실패 시 null |
| withOtherMedications[] | Object[] | N | 함께 먹는 약 확인 결과 (SAF-02). 빈 배열 → "확인된 정보가 없어요." ("함께 먹는 약과 확인된 문제가 없어요"로 쓰지 않음). AI 서버 실패 시 null → "지금은 확인하지 못했어요. 잠시 후 다시 시도해 주세요." |
| uncheckedChecks | String[] | N | 함께 먹는 약에서 끝내지 못한 검사. SAF-02 응답 전체 `uncheckedChecks` 중 `CONTRAINDICATION`·`DUPLICATE_INGREDIENT`만. 영양제·지난 약이거나 AI 서버 실패 시 null |
| medicationStatus | String | Y | 약 상태 `ACTIVE` / `COMPLETED`(기간 종료) / `STOPPED`(중단). 테이블 정의서 medication_status 값 그대로 |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 (AI 서버 실패 시 info·alcoholCaution·withOtherMedications만 null) | - | - |
| 403 Forbidden | 다른 사용자의 약 | FORBIDDEN | 접근 권한이 없습니다. |
| 404 Not Found | 없는 약 | MEDICATION_NOT_FOUND | 약 정보를 찾을 수 없습니다. |

### 음주 주의 판단 기준 (12/30 SAF-02 협의)

- 기준은 SAF-02 `byMedication[]` 중 이 약의 값이다.

| SAF-02 이 약의 값 | alcoholCaution | 화면 문구 |
| --- | --- | --- |
| `warningTypes`에 `ALCOHOL` | `{ hasCaution: true, sentence, sourceName }` | 주의 문장 + 출처 |
| `warningTypes`에 없고 약별 `uncheckedChecks`에 `ALCOHOL` | `null` | "확인하지 못했어요. 음주 전 의사 또는 약사에게 확인해 주세요." |
| 둘 다 없음 | `{ hasCaution: false, sentence: null, sourceName: null }` | "확인된 정보가 없어요." |

- `hasCaution: false`는 "마셔도 돼요"가 아니라 "확인된 정보가 없어요"로 보여준다.
- 음주 데이터를 적재하기 전에는 모든 약이 `null`이다.

### 함께 먹는 약 표시 기준 (12/31 협의)

| 상황 | 화면 |
| --- | --- |
| withOtherMedications 빈 배열, uncheckedChecks 빈 배열 | "확인된 정보가 없어요." |
| withOtherMedications 빈 배열, uncheckedChecks 값 있음 | "확인하지 못한 약이 있어요." |
| withOtherMedications 있음, uncheckedChecks 빈 배열 | 찾은 경고 표시 |
| withOtherMedications 있음, uncheckedChecks 값 있음 | 찾은 경고 + "확인하지 못한 약이 있어요." |
| AI 서버 실패 (ACTIVE 약인데 null) | "지금은 확인하지 못했어요. 잠시 후 다시 시도해 주세요." |

### 영양제·지난 약 (12/31 협의)

- 영양제(medicationType SUPPLEMENT)와 지난 약(medicationStatus COMPLETED·STOPPED)은 SAF-02 검사 대상이 아니다.
- 그래서 alcoholCaution·withOtherMedications·uncheckedChecks는 null이다.
- 화면은 "음주 주의"와 "함께 먹는 약" 칸을 모두 숨긴다. 검사를 시도했다가 실패한 것(서버 장애)과 구분하기 위해서다.
- COMPLETED는 끝나는 날이 지난 약을 메인 서버가 매일 00:00과 서버 시작 때 바꾼다 (ALM-03). 끝나는 날 당일은 ACTIVE다.
- 확인 필요: uncheckedChecks·medicationStatus 추가는 구현 전 종일 님 확인
