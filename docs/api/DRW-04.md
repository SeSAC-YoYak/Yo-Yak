# DRW-04

> 원본: 노션 'DRW-04' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/medications/past
기능명: 지난 약 목록 조회
담당자: 유지수
분류: 약 서랍
상태: 시작전
인증: 필

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | DRW-04 |
| 기능 | 지난 약 목록 조회 |
| Method | GET |
| URL | `/api/v1/medications/past` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-040 약 서랍 - 지난 약 탭 |
| 호출 시점 | 지난 약 탭을 열 때 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-049 (Should) |
| 설명 | 기간이 끝난 약(COMPLETED)과 중단한 약(STOPPED)을 끝난 날짜 최신순으로 돌려준다. 6주차 Should 점검 때 구현한다 (12/9 결정). |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |

### Query Parameter

| 이름 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| type | String | N | `PRESCRIPTION` / `OTC` / `SUPPLEMENT`. 없으면 전체 |
| limit | Integer | N | 기본 30, 최대 100 |

### Response Body

```json
{
  "success": true,
  "message": "조회했어요.",
  "data": {
    "medications": [
      {
        "medicationId": 31,
        "displayName": "○○정",
        "medicationType": "PRESCRIPTION",
        "prescriptionName": "감기약",
        "medicationStatus": "COMPLETED",
        "endedDate": "2026-12-23",
        "doseText": "1회 1정 · 하루 3번 · 식후 30분",
        "canRestart": true
      }
    ]
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| medicationStatus | String | Y | `COMPLETED` (기간 종료) / `STOPPED` (중단) |
| endedDate | String (date) | Y | 종료일 또는 중단한 날 |
| doseText | String | Y | 마지막 복용법 |
| canRestart | Boolean | Y | 영양제는 false (영양제 등록은 화면만) |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 (없으면 빈 배열) | - | - |
| 400 Bad Request | type·limit 값 오류 | INVALID_INPUT | 입력 값을 확인해 주세요. |
