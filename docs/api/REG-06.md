# REG-06

> 원본: 노션 'REG-06' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/drugs/{itemSeq}
기능명: 일반의약품 확인 (허가 용법)
담당자: 유지수
분류: 약 등록
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | REG-06 |
| 기능 | 일반의약품 확인 (허가 용법) |
| Method | GET |
| URL | `/api/v1/drugs/{itemSeq}` |
| 서버 | 메인 서버 → AI 서버 DRG-01(`/ai/v1/drugs/{itemSeq}`), DRG-02(`/ai/v1/drugs/{itemSeq}/dosage-limits`) |
| 사용 화면 | SCR-014 일반의약품 확인 |
| 호출 시점 | 검색 결과에서 약을 고를 때 |
| 인증 | 필요 |
| 관련 요구사항 | REQ-014, REQ-015 |
| 설명 | 제품명·성분과 등록 대상의 나이에 맞는 허가 용법 범위(1회 용량·하루 횟수)를 돌려준다. 나이는 메인 서버가 생년월일로 계산해 AI 서버에는 나이만 보낸다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Path Variable / Query Parameter

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| itemSeq (path) | String | Y | 품목기준코드 |
| targetUserId (query) | Long | N | 대신 등록이면 부모님 ID (부모님 나이 기준) |

### Response Body

```json
{
  "success": true,
  "message": "조회했어요.",
  "data": {
    "itemSeq": "200000004",
    "itemName": "타이레놀정500밀리그램(아세트아미노펜)",
    "etcOtc": "OTC",
    "ingredients": [
      {
        "mtralCode": "M000001",
        "ingredientName": "아세트아미노펜",
        "activeAmount": 500,
        "saltAmount": 500,
        "itemNameAmount": 500,
        "unit": "mg",
        "perAmount": 1,
        "perUnit": "정"
      }
    ],
    "usageText": "성인 1회 1~2정씩 1일 3~4회 ...",
    "usageSourceName": "식약처 의약품개요정보(e약은요)",
    "dosageLimit": {
      "doseMin": 1, "doseMax": 2, "doseUnit": "정",
      "freqMin": 1, "freqMax": 4,
      "dailyMax": 8, "dailyMaxUnit": "정"
    }
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| ingredients[] | Object[] | Y | 주성분과 함량. DRG-01 `ingredients[]`를 그대로 전달 (12/23) |
| ingredients[].activeAmount | Number | N | 유효성분 기준 함량. 뜻은 DRG-01과 같음 |
| ingredients[].saltAmount | Number | N | 염 기준 원료 함량. 뜻은 DRG-01과 같음 |
| ingredients[].itemNameAmount | Number | N | 품목명에 적힌 함량. 단일 성분 약만 채움 |
| ingredients[].unit | String | N | 세 값의 공통 단위 (환산할 수 있으면 mg) |
| ingredients[].perAmount / perUnit | Number / String | N | 함량의 기준 분량 (1정, 100mL 등) |
| usageText | String | N | 허가 용법 문구 (참고로 표시) |
| dosageLimit | Object | N | 스테퍼 범위. null이면 "허가 용법을 확인하지 못해 등록할 수 없어요. 약사에게 확인해 주세요"를 보여주고 다음으로 가지 않음 (12/9 결정: 등록 불가) |
- (12/23) 성분 함량은 DRG-01의 세 값을 그대로 전달한다. 화면(SCR-014)에는 `itemNameAmount`를 먼저 보여 주고, 없으면 `activeAmount`, 그것도 없으면 `saltAmount`를 보여 준다 (염 기준 함량은 품목명 함량과 다를 수 있어서).
- 범위를 넘는 선택은 화면에서 "허가된 용법을 넘었어요. 약사에게 먼저 확인해 주세요"로 막고, 저장(MED-02)에서도 다시 검사한다.

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 | - | - |
| 404 Not Found | DB에 없는 약 | DRUG_NOT_FOUND | 의약품 정보에서 찾지 못했어요. 약사에게 확인해 주세요. |
| 403 Forbidden | 연결되지 않은 targetUserId | GUARDIAN_NOT_CONNECTED | 접근 권한이 없습니다. |
| 503 Service Unavailable | AI 서버 실패 | AI_UNAVAILABLE | 잠시 후 다시 시도해 주세요. |
