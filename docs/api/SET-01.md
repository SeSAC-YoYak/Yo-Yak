# SET-01

> 원본: 노션 'SET-01' 페이지 · 2026-12-11 사본 (12/11 결정으로 내용 작성). 고칠 때는 노션을 먼저 고치고 이 파일을 다시 옮긴다.

Method: PATCH
URL: /api/v1/me/notification-settings
기능명: 알림 설정 저장 (켜기·끄기)
담당자: 정종일
분류: 설정
상태: 작성완료
인증: 필요

### 기본 정보

| 항목 | 내용 |
| --- | --- |
| API ID | SET-01 |
| 기능 | 알림 설정 저장 (켜기·끄기) |
| Method | PATCH |
| URL | `/api/v1/me/notification-settings` |
| 서버 | 메인 서버 |
| 사용 화면 | SCR-070 설정 |
| 호출 시점 | 알림 켜기·끄기 스위치를 바꿀 때 |
| 인증 | 필요 (본인만) |
| 관련 요구사항 | REQ-067, REQ-070 |
| 설명 | 설정의 알림 켜기·끄기를 `device_user.alarm_enabled`에 저장한다. 식사·취침 시간은 ONB-02로 따로 저장한다 (12/11: 알림 설정 저장은 이 API로 정함). 끄면 복용 알림과 보호자 알림이 모두 멈추고, 복용 체크는 사용자가 오늘 화면·체크리스트에서 직접 한다 (12/11 결정). |

### Request Header

| 이름 | 값 | 필수 | 설명 |
| --- | --- | --- | --- |
| X-Device-Token | `{deviceToken}` | Y | 기기 토큰 |
| Content-Type | application/json | Y |  |

### Request Body

```json
{
  "alarmEnabled": false
}
```

| 필드 | 타입 | 필수 | 설명 |
| --- | --- | --- | --- |
| alarmEnabled | Boolean | Y | true = 켜기, false = 끄기 |

### Response Body

```json
{
  "success": true,
  "message": "알림을 껐어요.",
  "data": { "alarmEnabled": false }
}
```

### 동작

- 끄면: 아직 띄우지 않은 복용 알림(DOSE)과 보호자 알림(GUARDIAN_UNCHECKED·GUARDIAN_MISSED)을 만들지 않는다. 오늘 화면·체크리스트의 회차와 복용 체크는 그대로 쓴다.
- 알림을 끈 동안에도 미복용 처리는 그대로 한다: 첫 알림 예정 시각 + 75분까지 체크하지 않은 약은 MISSED로 기록한다 (12/11 결정). 보호자 화면·캘린더에도 미복용으로 보이지만 보호자 알림은 보내지 않는다.
- 다시 켜면: 아직 첫 알림 전인 회차부터 알림을 다시 만든다.
- 내 상태 조회(ME-01) 응답에 `alarmEnabled`를 넣어 설정 화면 스위치 초기값으로 쓴다.

### Status Code · 예외 상황

| 상태 코드 | 상황 | errorCode | 안내 문구 |
| --- | --- | --- | --- |
| 200 OK | 저장 | - | - |
| 400 Bad Request | alarmEnabled 없음 | INVALID_INPUT | 입력 값을 확인해 주세요. |
| 401 Unauthorized | 기기 토큰 없음·불일치 | DEVICE_TOKEN_INVALID | 처음부터 다시 시작해 주세요. |

### 확인 필요

- 알림을 끈 복약자에게 보호자가 '알림 한 번 더'(GDN-07)를 보낼 수 있게 할지.
- 팀 노션에 같은 ID의 페이지가 먼저 만들어져 있다면 이 페이지와 합친다.
