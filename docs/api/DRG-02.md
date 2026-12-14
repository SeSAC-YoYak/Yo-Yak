# DRG-02

> 원본: 노션 'DRG-02' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /ai/v1/drugs/{itemSeq}/dosage-limits
기능명: 허가 용법·하루 최대 용량 조회
담당자: 한수민
분류: 의약품 정보
상태: 시작전
인증: 서버 간

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | DRG-02 |
| 기능 | 허가 용법·하루 최대 용량 조회 |
| Method | GET |
| URL | `/ai/v1/drugs/{itemSeq}/dosage-limits` |
| 서버 | AI 서버 (FastAPI) `routers/drugs.py` |
| 호출 주체 | 메인 서버 (일반의약품 용법 선택, 유지수), AI 서버 내부 (추가 복용 문의·대화로 약 수정, 김규리) |
| 사용 화면 | 약 등록 - 일반의약품 용법, AI 약 상담 - 더 먹어도 돼요? |
| 호출 시점 | 일반의약품 용법 화면에 들어갈 때, 상담에서 추가 복용을 물을 때 |
| 인증 | 서버 간 호출 |
| 관련 요구사항 | REQ-015, REQ-031, REQ-035, REQ-072 |
| 설명 | 나이에 맞는 1회 용량·하루 횟수 선택 범위와 하루 최대 용량을 돌려준다. 하루 최대 용량은 DUR 용량주의 → 허가정보 용법 문서 → 1회·하루 횟수 최대값 곱 순서로 채운 값이다 (정책정의서 5번). |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Internal-Api-Key | `{internalApiKey}` | Y | 서버 간 호출 키 |

### Path Variable

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| itemSeq | String | Y | 품목기준코드 |

### Query Parameter

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| age | Integer | N | 만 나이. 있으면 해당 나이 범위만 `applied`에 담음. 생년월일 대신 나이만 받는다 |

### Request Body

없음

### Response Body

```json
{
  "success": true,
  "message": "조회했어요.",
  "data": {
    "itemSeq": "200000004",
    "itemName": "○○정500밀리그램(아세트아미노펜)",
    "applied": {
      "ageFrom": 15,
      "ageTo": null,
      "doseMin": 1,
      "doseMax": 2,
      "doseUnit": "정",
      "freqMin": 1,
      "freqMax": 4,
      "dailyMax": 8,
      "dailyMaxUnit": "정",
      "limitSource": "UD_DOC",
      "sourceText": "성인 1회 1~2정씩 1일 3~4회 ..."
    },
    "limits": [],
    "ingredientDailyMax": [
      { "ingredientName": "아세트아미노펜", "maxDailyQty": "4g", "sourceName": "식약처 DUR 성분정보(용량주의)" }
    ]
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| applied | Object | N | `age`에 맞는 범위. `age`가 없거나 맞는 범위가 없으면 null |
| applied.doseMin / doseMax | Number | Y | 1회 최소·최대량 (선택 범위) |
| applied.doseUnit | String | Y | 단위 (정 / 캡슐 / 포 / mL) |
| applied.freqMin / freqMax | Integer | Y | 하루 최소·최대 횟수 |
| applied.dailyMax | Number | N | 하루 최대 용량 |
| applied.dailyMaxUnit | String | N | 하루 최대 용량 단위 |
| applied.limitSource | String | Y | `DUR_CAPACITY` / `UD_DOC` / `CALCULATED` |
| applied.sourceText | String | N | 근거 원문 |
| limits[] | Object[] | Y | `age`가 없을 때 나이별 범위 전체 (`applied`와 같은 구조) |
| ingredientDailyMax[] | Object[] | Y | 성분 기준 하루 최대 용량 (DUR 용량주의). 같은 성분 합산 비교에 씀 |
- 앱은 용량을 정해주지 않고 허가 정보만 보여준다. 범위를 넘는 선택을 막는 것(`DOSAGE_LIMIT_EXCEEDED`)은 메인 서버가 이 값으로 검사한다.

### Status Code

| 상태 코드 | 설명 |
| --- | --- |
| 200 OK | 조회 완료 |
| 400 Bad Request | 형식 오류 |
| 404 Not Found | DB에 없는 약 |
| 503 Service Unavailable | DB 연결 실패 |

### 예외 상황

| 상황 | 응답 코드 | errorCode | 처리 |
| --- | --- | --- | --- |
| itemSeq 형식 오류, age가 음수 | 400 | INVALID_INPUT | 요청 확인 |
| DB에 없는 약 | 404 | DRUG_NOT_FOUND | 메인 서버는 '확인 필요'로 처리 |
| 용법 범위를 만들지 못한 약 (문서 파싱 실패) | 200 | - | `applied: null`, `limits` 빈 배열. 화면은 "허가 용법을 확인하지 못해 등록할 수 없어요". 메인 서버는 등록을 막음(DOSAGE_LIMIT_UNAVAILABLE, 12/9 결정) |

### 확인 필요

- (12/9 결정) 용법 범위를 만들지 못한 일반의약품은 등록하지 않는다. 보호자 대신 등록·상담 등록도 같다.
- 처방약도 이 API로 하루 최대 용량을 볼지. 지금은 추가 복용 계산에서 처방약 용량은 판단하지 않는다.
