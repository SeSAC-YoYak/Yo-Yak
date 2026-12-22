# REC-01

> 원본: 노션 'REC-01' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/records
기능명: 월간 복용 기록 조회
담당자: 김성은
분류: 복용 기록
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | REC-01 |
| 기능 | 월간 복용 기록 조회 |
| Method | GET |
| URL | `/api/v1/records` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-050 복용 기록 |
| 호출 시점 | 기록 탭에 들어가거나 월을 바꿀 때 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-053, REQ-054 |
| 설명 | 한 달의 날짜별 복용 상태(모두 복용 / 일부 놓침 / 못 먹음 / 기록 없음)와 약·영양제 복용률을 돌려준다. 약 복용률은 약을 모두 먹은 회차 ÷ 예정 회차(회차 기준, 보호자 주간 복용률 GDN-06과 같은 단위), 영양제 복용률은 하루 횟수를 모두 채운 날 ÷ 먹어야 하는 날(하루 2번 중 1번만 먹은 날은 못 먹은 날)로 따로 계산한다. 색과 복용률 모두 시간이 지난 회차(첫 알림 시각이 지난 회차)만 넣는다 (12/9 결정). 날짜 색은 약(처방약·일반의약품) 기준이다. |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Query Parameter

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| month | String (YYYY-MM) | N | 없으면 이번 달 |

### Response Body

```json
{
  "success": true,
  "message": "조회했어요.",
  "data": {
    "month": "2026-12",
    "summary": { "medicationRate": 0.86, "supplementRate": 0.78 },
    "days": [
      { "date": "2026-12-07", "status": "ALL_TAKEN" },
      { "date": "2026-12-08", "status": "PARTIAL_MISSED" },
      { "date": "2026-12-09", "status": "NOT_TAKEN" },
      { "date": "2026-12-10", "status": "NO_RECORD" }
    ]
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| summary.medicationRate | Number | N | 이달 약 복용률 (0~1, 회차 기준). 예정이 없으면 null |
| summary.supplementRate | Number | N | 이달 영양제 복용률 |
| days[].status | String | Y | `ALL_TAKEN` (예정 약 모두 TAKEN) / `PARTIAL_MISSED` (일부만 TAKEN) / `NOT_TAKEN` (TAKEN 없음) / `NO_RECORD` (예정 없음). 오늘 이후 날짜는 넣지 않음 |
- '가족 복약 현황' 버튼 표시 여부는 GDN-04로 판단한다.

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 | - | - |
| 400 Bad Request | month 형식 오류 | INVALID_INPUT | 입력 값을 확인해 주세요. |

### 확인 필요

- (12/9 결정) 오늘은 시간이 지난 회차만으로 색과 복용률을 계산한다. 오늘 화면 진행률(TDY-01)·보호자 주간 복용률(GDN-06)도 같은 기준이다.
