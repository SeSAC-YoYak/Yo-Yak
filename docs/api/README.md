# API 명세서 목록

> 원본: 노션 'API 명세서' 데이터베이스 · 2026-12-11 내보내기 사본, 12/11 오후 결정 반영. API ID를 누르면 상세.
>
> 기준은 연결된 노션 하나다 (12/11 통일). REG-09·REG-10(AI 서버 쪽 약봉투 인식·이름 검색)은 팀 노션에만 있어 12/11에 연결된 노션으로 옮겼다. REG-01·REG-05는 메인 서버 API, REG-09·REG-10은 그 뒤에서 호출되는 AI 서버 API다 (REG-07 → SAF-01, CHT-02 → CHT-06과 같은 구조). SYS-01·SET-01은 연결된 노션 내용을 따른다.

- 메인 서버 `/api/v1` (프론트가 호출), AI 서버 `/ai/v1` (메인 서버만 호출, 인증 '서버 간'), INTERNAL은 서버 안 함수

## 알림

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [ALM-01](ALM-01.md) | GET | `/api/v1/alarms/pending` | 받을 알림 조회 (폴링) | 필요 | jongil J | 시작전 |
| [ALM-02](ALM-02.md) | POST | `/api/v1/alarms/{alarmId}/snooze` | 복용 알림 미루기 | 필요 | jongil J | 시작전 |
| [ALM-03](ALM-03.md) | INTERNAL | `AlarmScheduler (@Scheduled)` | 복용 회차 생성·재알림·미복용 스케줄러 |  | jongil J | 시작전 |
| [ALM-04](ALM-04.md) | POST | `/api/v1/alarms/{alarmId}/displayed` | 알림 표시 확인 (전달 완료 기록) | 필요 | jongil J | 시작전 |
| [SLT-01](SLT-01.md) | GET | `/api/v1/slots/{slotId}` | 복용 체크리스트 조회 | 필요 | jongil J | 시작전 |
| [SLT-02](SLT-02.md) | POST | `/api/v1/slots/{slotId}/take` | 복용 체크 (식사 여부 포함) | 필요 | jongil J | 시작전 |

## 상담

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [CHT-01](CHT-01.md) | POST | `/api/v1/chat/sessions` | 상담 시작 (질문 주제 선택) | 필요 | 김규리 | 시작전 |
| [CHT-02](CHT-02.md) | POST | `/api/v1/chat/sessions/{sessionId}/messages` | 상담 메시지 보내기 | 필요 | 김규리 | 시작전 |
| [CHT-03](CHT-03.md) | GET | `/api/v1/chat/sessions/{sessionId}/messages` | 상담 내역 조회 | 필요 | 김규리 | 시작전 |
| [CHT-04](CHT-04.md) | POST | `/api/v1/chat/actions/{actionId}/confirm` | 확인 카드 확인 (저장 반영) | 필요 | 김규리 | 시작전 |
| [CHT-05](CHT-05.md) | POST | `/api/v1/chat/actions/{actionId}/reject` | 확인 카드 거절 | 필요 | 김규리 | 시작전 |
| [CHT-06](CHT-06.md) | POST | `/ai/v1/chat` | 상담 답변 생성 (서버 간) | 서버 간 | 김규리 | 시작전 |

## 온보딩

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [DEV-01](DEV-01.md) | POST | `/api/v1/devices` | 기기 계정 생성 | 불필요 | jongil J | 시작전 |
| [ONB-01](ONB-01.md) | POST | `/api/v1/onboarding/consent` | 동의·기본 정보 저장 | 필요 | jongil J | 시작전 |
| [ONB-02](ONB-02.md) | PUT | `/api/v1/me/meal-times` | 식사·취침 시간 저장 | 필요 | jongil J | 시작전 |
| [ONB-03](ONB-03.md) | POST | `/api/v1/onboarding/complete` | 건강 정보 저장·온보딩 완료 | 필요 | jongil J | 시작전 |

## 질환

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [DIS-01](DIS-01.md) | GET | `/ai/v1/diseases/{diseaseCode}/cautions` | 질환 주의 약 조회 | 서버 간 | 한수민 | 시작전 |

## 복용 기록

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [DOS-01](DOS-01.md) | POST | `/api/v1/doses/{doseRecordId}/correct` | 지난 미복용 정정 | 필요 | jongil J | 시작전 |
| [DOS-02](DOS-02.md) | POST | `/api/v1/medications/{medicationId}/doses` | 필요할 때만 약 복용 기록 | 필요 | jongil J | 시작전 |
| [REC-01](REC-01.md) | GET | `/api/v1/records` | 월간 복용 기록 조회 | 필요 | 김성은 | 시작전 |
| [REC-02](REC-02.md) | GET | `/api/v1/records/{date}` | 날짜 상세 기록 조회 | 필요 | 김성은 | 시작전 |

## 의약품 정보

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [DRG-01](DRG-01.md) | GET | `/ai/v1/drugs/{itemSeq}` | 의약품 정보 조회 | 서버 간 | 한수민 | 작성완료 |
| [DRG-02](DRG-02.md) | GET | `/ai/v1/drugs/{itemSeq}/dosage-limits` | 허가 용법·하루 최대 용량 조회 | 서버 간 | 한수민 | 작성완료 |

## 약 서랍

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [DRW-01](DRW-01.md) | GET | `/api/v1/medications` | 약 서랍 조회 | 필요 | 유지수 | 시작전 |
| [DRW-02](DRW-02.md) | GET | `/api/v1/medications/{medicationId}` | 약 상세 조회 | 필요 | 유지수 | 시작전 |
| [DRW-03](DRW-03.md) | GET | `/api/v1/supplements/summary` | 영양제 탭 요약 | 필요 | 유지수 | 시작전 |
| [DRW-04](DRW-04.md) | GET | `/api/v1/medications/past` | 지난 약 목록 조회 | 필 | 유지수 | 시작전 |
| [DRW-05](DRW-05.md) | POST | `/api/v1/medications/{medicationId}/restart` | 지난 약 다시 먹기 | 필 | 유지수 | 시작전 |

## 보호자

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [GDN-01](GDN-01.md) | GET | `/api/v1/me/invite-code` | 내 초대 코드 조회 | 필요 | 김성은 | 시작전 |
| [GDN-02](GDN-02.md) | POST | `/api/v1/me/invite-code` | 초대 코드 새로 만들기 | 필요 | 김성은 | 시작전 |
| [GDN-03](GDN-03.md) | POST | `/api/v1/guardian/links` | 보호자 연결 (초대 코드 입력) | 필요 | 김성은 | 시작전 |
| [GDN-04](GDN-04.md) | GET | `/api/v1/guardian/links/me` | 내 보호자 연결 상태 조회 | 필요 | 김성은 | 시작전 |
| [GDN-05](GDN-05.md) | DELETE | `/api/v1/guardian/links/{linkId}` | 보호자 연결 해제 | 필요 | 김성은 | 시작전 |
| [GDN-06](GDN-06.md) | GET | `/api/v1/guardian/dashboard` | 가족 복약 현황 조회 | 필요 | 김성은 | 시작전 |
| [GDN-07](GDN-07.md) | POST | `/api/v1/guardian/nudge` | 알림 한 번 더 | 필요 | 김성은, jongil J | 시작전 |
| [GDN-08](GDN-08.md) | GET | `/api/v1/guardian/records/{date}` | 복약자 날짜별 약 복용 상세 조회 | 필요 | 김성은 | 시작전 |

## 내부

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [GRD-01](GRD-01.md) | INTERNAL | `guardrail.check_input()` | 위험 증상·답변 범위 확인 | - | 김성은 | 시작전 |
| [GRD-02](GRD-02.md) | INTERNAL | `verifier.verify_evidence()` | 답변 문장별 근거 검증 | - | 김성은 | 시작전 |

## 건강 정보

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [HLT-01](HLT-01.md) | GET | `/api/v1/me/health` | 내 건강 정보 조회 | 필요 | 김성은 | 시작전 |
| [HLT-02](HLT-02.md) | PUT | `/api/v1/me/health` | 내 건강 정보 수정 | 필요 | 김성은 | 시작전 |
| [HLT-03](HLT-03.md) | GET | `/api/v1/procedures` | 시술·수술 일정 목록 조회 | 필요 | 김성은 | 시작전 |
| [HLT-04](HLT-04.md) | POST | `/api/v1/procedures` | 시술·수술 일정 등록 | 필요 | 김성은 | 시작전 |
| [HLT-05](HLT-05.md) | GET | `/api/v1/me/emergency-card` | 응급 정보 카드 조회 | 필요 | 김성은 | 시작전 |

## 내 정보

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [ME-01](ME-01.md) | GET | `/api/v1/me` | 내 상태 조회 | 필요 | jongil J | 시작전 |
| [ME-02](ME-02.md) | PUT | `/api/v1/me/profile` | 내 정보(휴대폰 번호) 수정 | 필요 | jongil J | 시작전 |
| [ME-03](ME-03.md) | DELETE | `/api/v1/me` | 탈퇴 (내 데이터 모두 삭제) | 필요 | jongil J | 시작전 |

## 약 등록

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [MED-01](MED-01.md) | POST | `/api/v1/medications/preview` | 알림 미리보기 | 필요 | jongil J | 시작전 |
| [MED-02](MED-02.md) | POST | `/api/v1/medications` | 약 등록 | 필요 | jongil J | 시작전 |
| [REG-01](REG-01.md) | POST | `/api/v1/prescriptions/recognize` | 약봉투 사진 인식 | 필요 | 유지수 | 시작전 |
| [REG-02](REG-02.md) | GET | `/api/v1/registration-drafts` | 작성 중 등록 조회 | 필요 | 유지수 | 시작전 |
| [REG-03](REG-03.md) | PUT | `/api/v1/registration-drafts` | 작성 중 등록 저장 | 필요 | 유지수 | 시작전 |
| [REG-04](REG-04.md) | DELETE | `/api/v1/registration-drafts/{draftId}` | 임시 저장 취소 | 필요 | 유지수 | 시작전 |
| [REG-05](REG-05.md) | GET | `/api/v1/drugs/search` | 의약품 이름 검색 | 필요 | 유지수 | 시작전 |
| [REG-06](REG-06.md) | GET | `/api/v1/drugs/{itemSeq}` | 일반의약품 확인 (허가 용법) | 필요 | 유지수 | 시작전 |
| [REG-07](REG-07.md) | POST | `/api/v1/medications/safety-check` | 등록 전 확인 (메인) | 필요 | 유지수 | 시작전 |
| [REG-08](REG-08.md) | INTERNAL | `recognition.recognize_box()` | 약 상자 사진 인식 (대화로 등록) | 필요 | 유지수 | 시작전 |
| [REG-09](REG-09.md) | POST | `/ai/v1/prescriptions/recognize` | 약봉투 사진 인식 (서버 간) | 서버 간 | 유지수 | 시작전 |
| [REG-10](REG-10.md) | GET | `/ai/v1/drugs/search` | 의약품 이름 검색 (서버 간) | 서버 간 | 유지수 | 시작전 |

## 안전 확인

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [SAF-01](SAF-01.md) | POST | `/ai/v1/safety-check` | 등록 전 안전 확인 | 서버 간 | 한수민 | 시작전 |
| [SAF-02](SAF-02.md) | POST | `/ai/v1/drawer-warnings` | 약 서랍 경고 요약 | 서버 간 | 한수민 | 시작전 |
| [SAF-03](SAF-03.md) | POST | `/ai/v1/alcohol-cautions` | 음주 주의 조회 | 서버 간 | 한수민 | 시작전 |

## 설정

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [SET-01](SET-01.md) | PATCH | `/api/v1/me/notification-settings` | 알림 설정 저장 (켜기·끄기, 12/11) | 필요 | 정종일 | 작성완료 |

## 검색

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [SRC-01](SRC-01.md) | POST | `/ai/v1/search` | 의약품 정보 검색 (하이브리드) | 서버 간 | 한수민 | 시작전 |

## 영양제

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [SUP-01](SUP-01.md) | POST | `/ai/v1/supplements/check` | 영양제 탭 확인 | 서버 간 | 유지수 | 시작전 |

## 오늘

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [TDY-01](TDY-01.md) | GET | `/api/v1/today` | 오늘 화면 조회 | 필요 | jongil J | 시작전 |

## 시스템

| API ID | Method | URL | 기능 | 인증 | 담당 | 상태 |
| --- | --- | --- | --- | --- | --- | --- |
| [SYS-01](SYS-01.md) | GET | `/ai/v1/health` | AI 서버 상태 확인 | 불필요 | 유지수 | 작성완료 |
