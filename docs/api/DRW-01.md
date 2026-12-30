# DRW-01

> 원본: 노션 'DRW-01' 페이지 · 2026-12-11 내보내기 사본, 12/30 SAF-02 협의 내용 반영. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/medications
기능명: 약 서랍 조회
담당자: 유지수
분류: 약 서랍
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | DRW-01 |
| 기능 | 약 서랍 조회 |
| Method | GET |
| URL | `/api/v1/medications` |
| 서버 | 메인 서버 (경고 요약은 SAF-02 `/ai/v1/drawer-warnings` 호출) |
| 사용 화면 | SCR-040 약 서랍 (처방약·일반의약품 탭) |
| 호출 시점 | 약 서랍 탭에 들어올 때 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-043, REQ-044, REQ-062 |
| 설명 | ACTIVE 약을 처방약(처방 이름 묶음)·일반의약품·영양제로 나눠 돌려주고, 같은 성분 겹침·술과 함께 주의·병용금기 건수를 덧붙인다. 기간이 끝난 약·중단한 약은 뺀다. 영양제 성분 합계·주의는 DRW-03. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Response Body

```json
{
  "success": true,
  "message": "조회했어요.",
  "data": {
    "counts": { "prescription": 3, "otc": 1, "supplement": 3 },
    "warningSummary": {
      "duplicateIngredientCount": 1,
      "alcoholCautionCount": 2,
      "alcoholMedicationNames": ["○○정", "△△정"],
      "contraindicationCount": 0,
      "uncheckedChecks": ["ALCOHOL"]
    },
    "warningUnavailable": false,
    "prescriptions": [
      {
        "prescriptionId": 12,
        "prescriptionName": "감기약",
        "dispensedDate": "2026-12-21",
        "medications": [
          {
            "medicationId": 31,
            "displayName": "○○정",
            "doseText": "1회 1정 · 하루 3번 · 식후 30분",
            "durationType": "CUSTOM",
            "endDate": "2026-12-23",
            "remainingDays": 2,
            "totalDays": 3,
            "isAsNeeded": false,
            "isRegisteredByGuardian": false,
            "warningTypes": ["DUPLICATE_INGREDIENT", "ALCOHOL"]
          }
        ]
      }
    ],
    "otc": [],
    "supplements": [
      { "medicationId": 41, "displayName": "○○ 멀티비타민", "doseText": "1회 1정 · 아침 식후", "isRegisteredByGuardian": false }
    ]
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| counts | Object | Y | 탭별 개수 |
| warningSummary | Object | N | SAF-02 결과 요약. AI 서버 실패 시 null (warningUnavailable true) |
| warningSummary.uncheckedChecks | String[] | Y | 끝내지 못한 검사. SAF-02 응답 전체 `uncheckedChecks` 값 그대로. `ALCOHOL` / `CONTRAINDICATION` / `DUPLICATE_INGREDIENT` |
| warningUnavailable | Boolean | Y | true면 경고 요약 자리에 "잠시 후 다시 시도해 주세요" (목록은 그대로 표시) |
| 카드.remainingDays | Integer | N | D-n. CONTINUOUS·AS_NEEDED는 null |
| 카드.isAsNeeded | Boolean | Y | true면 카드에 [먹었어요] → DOS-02 |
| 카드.isRegisteredByGuardian | Boolean | Y | true면 작은 '보호자 등록' 표시 |
| 카드.warningTypes | String[] | Y | SAF-02 `byMedication` 값 |

### 경고 요약 표시 기준 (12/30 SAF-02 협의)

- 모르는 것은 0건으로 보여주지 않고 "확인하지 못했어요"로 보여준다.
- 같은 성분·음주 주의·병용금기 각각에 아래 기준을 적용한다.

| 건수 | uncheckedChecks에 해당 검사 | 화면 |
| --- | --- | --- |
| 0 | 없음 | 확인된 경고 없음 |
| 0 | 있음 | "확인하지 못했어요" |
| 1 이상 | 없음 | 확인된 경고 표시 |
| 1 이상 | 있음 | 확인된 경고 + 일부 약은 확인하지 못했다는 안내 |
| AI 서버 실패 | - | `warningSummary: null`, `warningUnavailable: true` → "잠시 후 다시 시도해 주세요" |

- 음주 데이터를 적재하기 전에는 약이 있으면 `uncheckedChecks`에 항상 `ALCOHOL`이 들어간다. 그래서 그동안 음주 주의는 "확인하지 못했어요"로 보인다.
- 확인하지 못한 약의 이름을 응답에 담는 칸(`uncheckedItems`)은 협의 중이다.

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 (약 없으면 빈 배열) | - | - |
| 401 Unauthorized | 토큰 없음·불일치 | DEVICE_TOKEN_INVALID | 처음부터 다시 시작해 주세요. |
- 보호자가 보는 부모님 약 목록은 GDN-06(가족 복약 현황)에 들어 있다.
