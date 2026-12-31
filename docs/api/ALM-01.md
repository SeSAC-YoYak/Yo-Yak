# ALM-01

> 원본: 노션 'ALM-01' 페이지 · 2026-12-11 내보내기 사본. 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: GET
URL: /api/v1/alarms/pending
기능명: 받을 알림 조회 (폴링)
담당자: jongil J
분류: 알림
상태: 시작전
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | ALM-01 |
| 기능 | 받을 알림 조회 (30초 폴링) |
| Method | GET |
| URL | `/api/v1/alarms/pending` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-021 전체 화면 복용 알림 (모든 화면), 보호자 알림 배너 |
| 호출 시점 | 앱이 열려 있는 동안 30초마다 (프론트 공통 훅 하나에서만) |
| 인증 | 필요 |
| 관련 요구사항 | REQ-023, REQ-026, REQ-027, REQ-058, REQ-059 / NFR-009 |
| 설명 | `alarm` 테이블에서 내가 받을 알림 중 지금 유효한 것을 돌려준다(아래 '돌려주는 알림 규칙'). 조회만으로는 전달 완료로 기록하지 않고, 앱이 화면에 띄운 뒤 ALM-04로 알려야 `delivered_at`을 기록한다. 응답이 중간에 끊겨도 다음 조회에서 다시 받는다 (12/9 결정). 알림은 스케줄러(내부)가 15·15·30분 규칙으로 만든다. 영양제만 있는 회차는 알림이 없다. |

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
    "alarms": [
      {
        "alarmId": 502,
        "alarmType": "DOSE",
        "slotId": 88,
        "slotType": "LUNCH",
        "scheduledAt": "2026-12-21T13:00:00+09:00",
        "alarmStep": 3,
        "canSnooze": true,
        "nextAlarmAt": "2026-12-21T14:00:00+09:00",
        "guardianNotified": true,
        "uncheckedCount": 1,
        "senderName": null,
        "patientName": null
      }
    ],
    "pollIntervalSeconds": 30
  }
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| alarms[].alarmType | String | Y | `DOSE` (복용 알림) / `NUDGE` (보호자의 알림 한 번 더) / `GUARDIAN_UNCHECKED` (30분 미확인, 보호자에게) / `GUARDIAN_MISSED` (미복용, 보호자에게) |
| alarms[].alarmStep | Integer | N | DOSE의 1~4. 4는 마지막 알림 |
| alarms[].canSnooze | Boolean | Y | 4단계면 false ("14:15까지 기록이 없으면 '못 먹음'으로 기록하고 보호자에게 알려요") |
| alarms[].guardianNotified | Boolean | N | 3단계 상태 줄 "30분이 지났어요 · 보호자에게도 알렸어요" |
| alarms[].uncheckedCount | Integer | N | 체크하지 않은 약 개수 |
| alarms[].senderName | String | N | NUDGE일 때 보낸 보호자 이름 |
| alarms[].patientName | String | N | GUARDIAN_*일 때 복약자 이름 |
| pollIntervalSeconds | Integer | Y | 폴링 간격 (30) |

### 돌려주는 알림 규칙 (12/9 결정)

| 규칙 | 내용 |
| --- | --- |
| 기본 | 아직 응답(먹었어요·미룰게요)하지 않았고 표시 시각이 지난 알림 |
| 진행 중인 회차 | 회차마다 가장 최근 단계 알림 1개만 돌려준다. 앱을 오래 닫았다 열어도 쌓인 1~4단계를 모두 띄우지 않는다 |
| 처리가 끝난 회차 | 이미 모두 복용했거나 미복용으로 처리된 회차의 알림은 다음 알림이 생기기 전까지 가장 최근 1개만 남기고 나머지는 돌려주지 않는다. 단, 날짜가 지난 회차의 복용 알림(DOSE·NUDGE)은 돌려주지 않는다. 체크할 수 없으므로(SLT-02) 지난 미복용 카드에서 고친다 (12/30) |
| 보호자 연결 해제 | 연결이 해제된 뒤에는 그 연결의 보호자 알림(GUARDIAN_UNCHECKED·GUARDIAN_MISSED·NUDGE)을 돌려주지 않는다 (정책정의서 1번: 해제하면 복약자 정보를 볼 수 없음) |
| 전달 완료 기록 | 조회 때가 아니라 앱이 띄운 뒤 ALM-04로 기록한다 |
| 여러 탭 | 같은 사람이 탭을 여러 개 열면 모든 탭에 같은 알림을 돌려주고 모든 탭에 띄운다 |
| 중복 방지 | 한 탭 안에서는 이미 띄운 alarmId를 다시 띄우지 않는다 (프론트 공통 폴링 훅에서 걸러냄). 어느 탭에서든 응답하면 다음 조회부터 모든 탭에서 빠진다 |

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 조회 성공 (없으면 빈 배열) | - | - |
| 401 Unauthorized | 토큰 없음·불일치 | DEVICE_TOKEN_INVALID | 처음부터 다시 시작해 주세요. |

### 내부 동작 (스케줄러, API 아님)

| 시각 (첫 알림 13:00 기준) | 처리 |
| --- | --- |
| 13:00 / 13:15 / 13:30 / 14:00 | 체크 안 한 약이 있으면 DOSE 1~4단계 생성 |
| 13:30 | 보호자에게 GUARDIAN_UNCHECKED |
| 14:15 | 남은 약 MISSED 기록, 보호자에게 GUARDIAN_MISSED |
